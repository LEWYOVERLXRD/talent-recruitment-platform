#!/usr/bin/env bash
# =============================================================================
# Exp1~Exp4 + FAISS GPU suite scheduler (multi-GPU, parallel by free GPU slots)
#
# Usage:
#   GPUS="0,1,2,3" bash ml/benchmarks/run_gpu_suite.sh
#   bash ml/benchmarks/run_gpu_suite.sh --gpus 0,1 --out-dir results_bundle
#   bash ml/benchmarks/run_gpu_suite.sh --dry-run
#   SMOKE=1 bash ml/benchmarks/run_gpu_suite.sh --out-dir .tmp/suite_smoke
#
# Env overrides:
#   PYTHON_BIN            python interpreter (default: python)
#   GPUS                  comma separated GPU ids; auto-detected from nvidia-smi
#                         free memory when empty (fallback: 0)
#   MIN_FREE_MB           minimum free GPU memory to select a GPU (default 2000)
#   RESULTS_DIR           output bundle dir (default: <repo>/results_bundle)
#   EXP1_MODELS           default "hfl/rbt3 hfl/chinese-roberta-wwm-ext hfl/chinese-macbert-base"
#   EXP1_STRATEGIES       default "full lora"
#   EXP1_LORA_CONFIGS     "r:targets" entries, default "8:qv" (e.g. "4:qv 8:qv 16:qv 8:qkvo_ffn")
#   EXP1_SEEDS            default "42,43,44,45,46"
#   EXP2_MODEL            default "Qwen/Qwen2.5-7B-Instruct"
#   EXP2_SHOTS            default "0 3"
#   EXP2_BASE_MODEL       default "hfl/chinese-macbert-base" (best Exp1 LoRA backbone)
#   EXP2_SMALL_ADAPTER    override Exp1 adapter dir for sys2_small_lora
#                         (default: macbert-base lora r=8 qkvo_ffn seed42)
#   EXP4_BASE_MODEL       default "BAAI/bge-small-zh-v1.5"
#   FAISS_SIZES           default "1000,10000,50000,100000"
#   FAISS_QUERIES         default 100
# =============================================================================
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${PYTHON_BIN:-python}"
OUT_DIR="${RESULTS_DIR:-$ROOT/results_bundle}"
GPUS="${GPUS:-}"
MIN_FREE_MB="${MIN_FREE_MB:-2000}"
DRY_RUN=0
SMOKE="${SMOKE:-0}"

while [ $# -gt 0 ]; do
  case "$1" in
    --gpus) GPUS="$2"; shift 2 ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --python) PY="$2"; shift 2 ;;
    --smoke) SMOKE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,40p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

# ---------------------------------------------------------------------------
# GPU discovery
# ---------------------------------------------------------------------------
if [ -z "$GPUS" ]; then
  if [ "$SMOKE" = "1" ]; then
    GPUS="0"
  elif command -v nvidia-smi >/dev/null 2>&1; then
    # Only pick idle GPUs (memory.used < 500 MiB), at most 4 concurrent slots.
    GPUS="$(nvidia-smi --query-gpu=index,memory.used --format=csv,noheader,nounits 2>/dev/null \
      | awk -F',' '{gsub(/ /,"",$1); gsub(/ /,"",$2); if (($2+0) < 500) print $1}' \
      | head -n 4 | paste -sd, - || true)"
  fi
  if [ -z "$GPUS" ]; then
    echo "[warn] no free GPU detected via nvidia-smi; falling back to GPU 0" >&2
    GPUS="0"
  fi
fi
IFS=',' read -r -a GPU_LIST <<< "$GPUS"
N_GPUS=${#GPU_LIST[@]}
if [ "$N_GPUS" -eq 0 ]; then
  echo "No GPUs configured" >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------
if [ "$SMOKE" = "1" ]; then
  EXP1_MODELS="${EXP1_MODELS:-hfl/rbt3}"
  EXP1_STRATEGIES="${EXP1_STRATEGIES:-lora}"
  EXP1_SEEDS="${EXP1_SEEDS:-42}"
  EXP1_LORA_CONFIGS="${EXP1_LORA_CONFIGS:-4:qv}"
  EXP2_SHOTS="${EXP2_SHOTS:-0}"
  FAISS_SIZES="${FAISS_SIZES:-200,1000}"
  FAISS_QUERIES="${FAISS_QUERIES:-20}"
else
  EXP1_MODELS="${EXP1_MODELS:-hfl/rbt3 hfl/chinese-roberta-wwm-ext hfl/chinese-macbert-base}"
  EXP1_STRATEGIES="${EXP1_STRATEGIES:-full lora}"
  EXP1_SEEDS="${EXP1_SEEDS:-42,43,44,45,46}"
  EXP1_LORA_CONFIGS="${EXP1_LORA_CONFIGS:-8:qv}"
  EXP2_SHOTS="${EXP2_SHOTS:-0 3}"
  FAISS_SIZES="${FAISS_SIZES:-1000,10000,50000,100000}"
  FAISS_QUERIES="${FAISS_QUERIES:-100}"
fi
EXP2_MODEL="${EXP2_MODEL:-Qwen/Qwen2.5-7B-Instruct}"
# Exp1 best lightweight LoRA (by multi-seed e2e micro F1): macbert-base / lora r=8 qkvo_ffn, seed 42
EXP2_BASE_MODEL="${EXP2_BASE_MODEL:-hfl/chinese-macbert-base}"
EXP4_BASE_MODEL="${EXP4_BASE_MODEL:-BAAI/bge-small-zh-v1.5}"
EXP1_NBOOT="${EXP1_NBOOT:-1000}"

BENCH="$ROOT/ml/benchmarks"
q() { printf '%q' "$1"; }

JOB_LABELS=()
JOB_CMDS=()
enqueue() {
  JOB_LABELS+=("$1")
  JOB_CMDS+=("$2")
}

# ---------------------------------------------------------------------------
# Job definitions
# ---------------------------------------------------------------------------
# --- Exp1: one job per (model, strategy/lora-config, seed) ---
IFS=',' read -r -a SEED_LIST <<< "$EXP1_SEEDS"
if [ "$SMOKE" = "1" ]; then
  EXP1_EXTRA="--smoke"
else
  EXP1_EXTRA=""
fi
for model in $EXP1_MODELS; do
  for strategy in $EXP1_STRATEGIES; do
    for seed in "${SEED_LIST[@]}"; do
      if [ "$strategy" = "lora" ]; then
        for cfg in $EXP1_LORA_CONFIGS; do
          r="${cfg%%:*}"
          targets="${cfg##*:}"
          label="exp1_$(echo "$model" | tr '/-' '__')_lora_r${r}_${targets}_seed${seed}"
          cmd="$(q "$PY") $(q "$BENCH/exp1_skill_ner/run_exp1.py") --models $(q "$model") --strategies lora --lora-r ${r} --lora-targets $(q "$targets") --seeds ${seed} --out-dir $(q "$OUT_DIR/exp1_runs") $EXP1_EXTRA"
          enqueue "$label" "$cmd"
        done
      else
        label="exp1_$(echo "$model" | tr '/-' '__')_${strategy}_seed${seed}"
        cmd="$(q "$PY") $(q "$BENCH/exp1_skill_ner/run_exp1.py") --models $(q "$model") --strategies $(q "$strategy") --seeds ${seed} --out-dir $(q "$OUT_DIR/exp1_runs") $EXP1_EXTRA"
        enqueue "$label" "$cmd"
      fi
    done
  done
done

# --- Exp2: Qwen2.5-7B LLM extraction + cascade for each shot setting ---
# Non-smoke sys2_small_lora uses the Exp1 rbt3 LoRA r=8 qv seed=42 adapter if
# available (waits up to EXP2_ADAPTER_WAIT_S seconds for it to appear).
for shot in $EXP2_SHOTS; do
  if [ "$SMOKE" = "1" ]; then
    cmd="$(q "$PY") $(q "$BENCH/exp2_hybrid_cascade/run_exp2.py") --smoke --shot ${shot} --out-dir $(q "$OUT_DIR/exp2_qwen_${shot}shot")"
    enqueue "exp2_llm_${shot}shot" "$cmd"
  else
    adapter="${EXP2_SMALL_ADAPTER:-$OUT_DIR/exp1_runs/checkpoints/hfl_chinese_macbert_base_lora_r8_qkvo_ffn_seed42}"
    wait_s="${EXP2_ADAPTER_WAIT_S:-7200}"
    cmd="adapter=$(q "$adapter"); waited=0; while [ ! -f \"\$adapter/adapter_config.json\" ]; do if [ \"\$waited\" -ge ${wait_s} ]; then echo \"ERROR: Exp1 adapter not found at \$adapter after ${wait_s}s\" >&2; exit 3; fi; sleep 10; waited=\$((waited+10)); done; $(q "$PY") $(q "$BENCH/exp2_hybrid_cascade/run_exp2.py") --small-backend torch --base-model $(q "$EXP2_BASE_MODEL") --adapter-path \"\$adapter\" --llm-backend hf_local --model $(q "$EXP2_MODEL") --shot ${shot} --out-dir $(q "$OUT_DIR/exp2_qwen_${shot}shot")"
    enqueue "exp2_llm_${shot}shot" "$cmd"
  fi
done

# --- Exp3: recall weight search + FAISS scaling ---
if [ "$SMOKE" = "1" ]; then
  enqueue "exp3_recall" "$(q "$PY") $(q "$BENCH/exp3_hybrid_recall_faiss/run_exp3_recall.py") --smoke --out-dir $(q "$OUT_DIR/exp3_recall")"
  enqueue "exp3_faiss" "$(q "$PY") $(q "$BENCH/exp3_hybrid_recall_faiss/bench_faiss_scaling.py") --smoke --out-dir $(q "$OUT_DIR/exp3_faiss")"
else
  enqueue "exp3_recall" "$(q "$PY") $(q "$BENCH/exp3_hybrid_recall_faiss/run_exp3_recall.py") --embed-backend hf --embed-model BAAI/bge-small-zh-v1.5 --out-dir $(q "$OUT_DIR/exp3_recall")"
  enqueue "exp3_faiss" "$(q "$PY") $(q "$BENCH/exp3_hybrid_recall_faiss/bench_faiss_scaling.py") --sizes ${FAISS_SIZES} --queries ${FAISS_QUERIES} --out-dir $(q "$OUT_DIR/exp3_faiss")"
fi

# --- Exp4: BGE domain contrastive training then evaluation (chained) ---
if [ "$SMOKE" = "1" ]; then
  cmd4_train="$(q "$PY") $(q "$BENCH/exp4_bge_domain_ft/train_bge_lora.py") --smoke --out-dir $(q "$OUT_DIR/exp4_bge")"
  cmd4_eval="$(q "$PY") $(q "$BENCH/exp4_bge_domain_ft/eval_bge_comparison.py") --smoke --ft-adapter $(q "$OUT_DIR/exp4_bge/toy_adapter.npz") --out-dir $(q "$OUT_DIR/exp4_eval")"
else
  cmd4_train="$(q "$PY") $(q "$BENCH/exp4_bge_domain_ft/train_bge_lora.py") --base-model $(q "$EXP4_BASE_MODEL") --strategy lora --lora-r 8 --lora-targets qv --epochs 3 --batch-size 32 --out-dir $(q "$OUT_DIR/exp4_bge")"
  cmd4_eval="$(q "$PY") $(q "$BENCH/exp4_bge_domain_ft/eval_bge_comparison.py") --orig-backend hf --ft-backend hf --ft-adapter $(q "$OUT_DIR/exp4_bge/adapter") --base-model $(q "$EXP4_BASE_MODEL") --out-dir $(q "$OUT_DIR/exp4_eval")"
fi
enqueue "exp4_bge_train_eval" "$cmd4_train && $cmd4_eval"

N_JOBS=${#JOB_LABELS[@]}

if [ "$DRY_RUN" = "1" ]; then
  echo "[dry-run] GPUs=${GPU_LIST[*]} (slots=${N_GPUS}) jobs=${N_JOBS} out=${OUT_DIR} smoke=${SMOKE}"
  for ((i = 0; i < N_JOBS; i++)); do
    echo "[gpu ${GPU_LIST[$((i % N_GPUS))]}] ${JOB_LABELS[$i]}: ${JOB_CMDS[$i]}"
  done
  exit 0
fi

mkdir -p "$OUT_DIR/logs"
FAIL_FILE="$OUT_DIR/logs/failed_jobs.txt"
: > "$FAIL_FILE"

echo "[scheduler] GPUs=${GPU_LIST[*]} slots=${N_GPUS} jobs=${N_JOBS} smoke=${SMOKE} out=${OUT_DIR}"
for ((gi = 0; gi < N_GPUS; gi++)); do
  gpu="${GPU_LIST[$gi]}"
  (
    for ((i = 0; i < N_JOBS; i++)); do
      if [ $((i % N_GPUS)) -ne "$gi" ]; then
        continue
      fi
      label="${JOB_LABELS[$i]}"
      cmd="${JOB_CMDS[$i]}"
      log="$OUT_DIR/logs/${label}.log"
      echo "[$(date '+%H:%M:%S')] GPU=${gpu} START ${label}" | tee -a "$OUT_DIR/logs/scheduler.log"
      if CUDA_VISIBLE_DEVICES="${gpu}" bash -c "$cmd" >"$log" 2>&1; then
        echo "[$(date '+%H:%M:%S')] GPU=${gpu} DONE  ${label}" | tee -a "$OUT_DIR/logs/scheduler.log"
      else
        echo "[$(date '+%H:%M:%S')] GPU=${gpu} FAIL  ${label} (log: ${log})" | tee -a "$OUT_DIR/logs/scheduler.log" >&2
        echo "${label}" >> "$FAIL_FILE"
      fi
    done
  ) &
done
wait

# ---------------------------------------------------------------------------
# Aggregation & bundle summary
# ---------------------------------------------------------------------------
if ls "$OUT_DIR/exp1_runs"/run_*.json >/dev/null 2>&1; then
  echo "[post] aggregating Exp1 runs..."
  "$PY" "$BENCH/exp1_skill_ner/aggregate_exp1.py" \
    --runs-dir "$OUT_DIR/exp1_runs" --out-dir "$OUT_DIR/exp1_aggregate" \
    --n-boot "$EXP1_NBOOT" >"$OUT_DIR/logs/aggregate_exp1.log" 2>&1 || \
    echo "[warn] Exp1 aggregation failed; see $OUT_DIR/logs/aggregate_exp1.log" >&2
fi

{
  echo "# GPU suite results bundle"
  echo ""
  echo "- GPUs: ${GPU_LIST[*]} (${N_GPUS} slots)"
  echo "- Smoke: ${SMOKE}"
  echo "- Jobs: ${N_JOBS}"
  echo ""
  echo "## Result directories"
  for d in exp1_runs exp1_aggregate exp2_qwen_0shot exp2_qwen_3shot exp3_recall exp3_faiss exp4_bge exp4_eval; do
    if [ -d "$OUT_DIR/$d" ]; then
      echo "- \`$d/\`"
    fi
  done
  echo ""
  echo "## Failed jobs"
  if [ -s "$FAIL_FILE" ]; then
    sed 's/^/- /' "$FAIL_FILE"
  else
    echo "(none)"
  fi
  echo ""
  echo "## Logs"
  echo "- \`logs/scheduler.log\` and per-job \`logs/<job>.log\`"
} > "$OUT_DIR/SUMMARY.md"

if [ -s "$FAIL_FILE" ]; then
  echo "[scheduler] completed with failures: $(tr '\n' ' ' < "$FAIL_FILE")" >&2
  exit 1
fi
echo "[scheduler] all ${N_JOBS} jobs completed successfully; results in ${OUT_DIR}"

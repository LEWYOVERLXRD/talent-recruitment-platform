<template>
  <el-config-provider :locale="zhCn">
    <AppLayout v-if="$route.meta.requiresAuth">
      <el-result
        v-if="accessDenied"
        icon="warning"
        title="403"
        sub-title="当前账号无权访问此页面"
      >
        <template #extra>
          <el-button type="primary" @click="$router.push({ name: 'Home' })">返回工作台</el-button>
        </template>
      </el-result>
      <router-view v-else />
    </AppLayout>
    <router-view v-else />
  </el-config-provider>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { useUserStore } from '@/stores/user'
import { canAccessRoles } from '@/utils/permissions'
import AppLayout from '@/layouts/AppLayout.vue'

const route = useRoute()
const userStore = useUserStore()
const accessDenied = computed(() => !canAccessRoles(route.meta.roles, userStore.role))
</script>

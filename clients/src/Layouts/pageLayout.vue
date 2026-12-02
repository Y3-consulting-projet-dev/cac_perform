<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import Header from '@/components/Header.vue'
import api from '@/api/index'

const route = useRoute()

// Bandeau du mode test sur le réseau local : affiché sur tous les écrans quand
// le serveur l'indique (GET /api/v1/environnement, api/src/utils/mode_test.py).
const modeTest = ref(false)
onMounted(async () => {
  try {
    const { data } = await api.get('/environnement')
    modeTest.value = !!data?.data?.mode_test
  } catch {
    modeTest.value = false
  }
})

// Affiche le Header si la route définit `meta.showHeader === true`
// Sinon, par défaut on affiche le header sur la page 'home'.
const showHeader = computed(() => {
  if (route.meta?.showHeader !== undefined) {
    return route.meta.showHeader
  }
  return true
})
</script>

<template>
  <div class="h-screen flex flex-col bg-[#f5f7fa]">

    <!-- MODE TEST : bandeau permanent -->
    <div v-if="modeTest" role="status" data-bandeau-mode-test
         class="shrink-0 px-4 py-1.5 bg-orange-100 text-orange-700 text-sm font-semibold text-center">
      Environnement de test – données fictives · n'importez aucun fichier réel
    </div>

    <!-- HEADER FIXE -->
    <Header v-if="showHeader" class="shrink-0" />

    <!-- ZONE APP -->
    <div class="flex flex-1 overflow-hidden">
      <slot />
    </div>

  </div>
</template>

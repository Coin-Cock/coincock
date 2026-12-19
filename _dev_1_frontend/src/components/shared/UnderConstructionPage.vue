<script setup>
import constructionBarrier from '@/assets/images/construction-barrier.svg'
</script>

<template>
  <section class="under-construction-page">
    <img class="under-construction-page__image" :src="constructionBarrier" alt="" />
    <h2 class="under-construction-page__title">
      {{ $t('ui.app.text.under_construction') }}
    </h2>
  </section>
</template>

<style scoped>
.under-construction-page {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 32px;
  min-height: 60vh;
  padding: 48px 24px;
  box-sizing: border-box;
  text-align: center;
}

.under-construction-page__image {
  display: block;
  width: min(280px, 70%);
  height: auto;
}

.under-construction-page__title {
  margin: 0;
  color: var(--text-primary);
  font-size: clamp(28px, 4vw, 40px);
  font-weight: 700;
  line-height: 1.4;
}
</style>

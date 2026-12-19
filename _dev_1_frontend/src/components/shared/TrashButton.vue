<template>
  <button type="button" class="trash-button">
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M10 11V17M14 11V17M4 7H20M6 7L7 19C7.07 19.84 7.77 20.5 8.61 20.5H15.39C16.23 20.5 16.93 19.84 17 19L18 7M9.5 7V4.8C9.5 4.36 9.86 4 10.3 4H13.7C14.14 4 14.5 4.36 14.5 4.8V7" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
  </button>
</template>

<style scoped>
.trash-button {
  width: 24px;
  height: 24px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--text-secondary);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.trash-button:hover:not(:disabled) { color: var(--accent-red); }
.trash-button:disabled { opacity: 0.55; cursor: not-allowed; }
.trash-button svg { width: 14px; height: 14px; display: block; }
</style>

<template>
  <button type="button" class="avatar-remove-button">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
      stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7" />
    </svg>
  </button>
</template>

<style scoped>
.avatar-remove-button {
  position: absolute;
  inset: auto 0 0;
  width: 100%;
  height: 23%;
  display: grid;
  place-items: center;
  padding: 0;
  border: none;
  border-top: 1px solid var(--border-color);
  background: rgb(0 0 0 / 40%);
  backdrop-filter: grayscale(1);
  color: #ddd;
  cursor: pointer;
  transition: background-color 0.2s ease, color 0.2s ease;
}

[data-theme='light'] .avatar-remove-button {
  background: rgb(255 255 255 / 65%);
  color: #333;
}

.avatar-remove-button:not(:disabled):is(:hover, :focus-visible) {
  background: color-mix(in srgb, var(--accent-red) 40%, transparent);
  color: var(--accent-red);
}

[data-theme='light'] .avatar-remove-button:not(:disabled):is(:hover, :focus-visible) {
  background: color-mix(in srgb, var(--accent-red) 30%, #fff);
  color: #9d1b2f;
}

.avatar-remove-button:focus-visible {
  outline: 1px solid currentColor;
  outline-offset: -2px;
}

.avatar-remove-button svg {
  width: 13%;
  aspect-ratio: 1;
}
</style>

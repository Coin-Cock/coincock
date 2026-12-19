<script setup>
import { useId } from 'vue'
defineProps({ modelValue: String, options: Array, disabled: Boolean })
defineEmits(['update:modelValue'])
const id = useId()
</script>
<template>
  <div class="segmented-control" :class="{ 'disabled-mode': disabled }">
    <template v-for="option in options" :key="option.value">
      <input
        :id="`${id}-${option.value}`"
        type="radio"
        :name="id"
        :value="option.value"
        :checked="modelValue === option.value"
        :disabled="disabled"
        @change="$emit('update:modelValue', option.value)"
      />
      <label :for="`${id}-${option.value}`" :class="option.className">
        <slot name="label" :option="option">{{ option.label }}</slot>
      </label>
    </template>
  </div>
</template>

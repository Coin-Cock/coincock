// src/composables/useLockControl.js

/**
 * 万能锁定控制器
 * @param {Object} props - 组件的 props 对象
 * @returns {Object} 控制函数集
 */
export function useLockControl(props) {
  // 核心判断逻辑
  const isLocked = (field) => {
    // 只有在嵌入模式下才生效
    // if (props.mode !== 'EMBEDDED') return false

    // 防御性检查
    if (!props.lockedFields || !Array.isArray(props.lockedFields)) return false

    return props.lockedFields.includes(field)
  }

  // 生成通用的样式类
  const lockClass = (field) => {
    return {
      'disabled-mode': isLocked(field),
      'locked-text': isLocked(field), // 可选：给锁定的文本加特殊颜色
    }
  }

  return {
    isLocked,
    lockClass,
  }
}

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { tGlobal } from '@/i18n'

defineOptions({ name: 'PlanCardTreeNode' })

const props = defineProps({
  node: { type: Object, required: true },
  selectedPlanId: { type: String, default: '' },
  highlightedPlanId: { type: String, default: '' },
  highlightTone: { type: String, default: '' },
  highlightedRelayRoles: { type: Array, default: () => [] },
  highlightedTaskId: { type: String, default: '' },
  highlightedTaskTone: { type: String, default: '' },
  activeContext: { type: Object, default: null },
  isRoot: { type: Boolean, default: false },
})

const emit = defineEmits([
  'node-enter',
  'node-leave',
  'toggle-plan',
  'configure-relay',
  'toggle-relay-task',
])

const graphRootRef = ref(null)
const lineSegments = ref([])
const controlWaveSegments = ref([])
const controlledArcSegments = ref([])
const floatingTooltip = ref({ visible: false, text: '', sections: [], left: 0, top: 0 })
const svgSize = ref({ width: 0, height: 0 })
const controlledArcArrowMarkerId = `plan-tree-controlled-arc-arrow-${Math.random()
  .toString(36)
  .slice(2, 10)}`
let lineUpdateFrame = 0
let graphResizeObserver = null

const normalizeText = (value) => String(value || '').trim()

const getNodePlanId = (treeNode) => normalizeText(treeNode?.planId || treeNode?.plan?.plan_id)

const getNormalizedStatus = (value) => normalizeText(value || '').toUpperCase()
const TREE_TERMINAL_PLAN_STATUSES = new Set(['COMPLETED', 'CANCELLED', 'FAILED', 'PARTIAL'])
const getRelayNode = (rowNode, role) => (
  role === 'relayA' ? rowNode?.node?.relayA : rowNode?.node?.relayB
)

const isHeadConfigurable = (treeNode) => {
  if (!treeNode?.isHandoff) return false
  if (TREE_TERMINAL_PLAN_STATUSES.has(getNormalizedStatus(treeNode?.plan?.status))) return false
  return (Array.isArray(treeNode?.planTaskIds) ? treeNode.planTaskIds : []).length <= 0
}

const isRelayConfigurable = (rowNode, role) => {
  const treeNode = rowNode?.node
  if (!treeNode?.isHandoff) return false
  if (TREE_TERMINAL_PLAN_STATUSES.has(getNormalizedStatus(treeNode?.plan?.status))) return false
  if (normalizeText(treeNode?.plan?.params?.handoffType).toUpperCase() === 'BRACKET') return false
  const relayNode = getRelayNode(rowNode, role)
  return !normalizeText(relayNode?.taskId) && getNormalizedStatus(relayNode?.status) === 'WAITING_CONFIG'
}

const isRelayTaskOpenable = (rowNode, role) => !!normalizeText(getRelayNode(rowNode, role)?.taskId)

const isRelayNodeClickable = (rowNode, role) => (
  isRelayConfigurable(rowNode, role) || isRelayTaskOpenable(rowNode, role)
)

const getRelayModeKey = (treeNode) => normalizeText(treeNode?.relayModeText).toUpperCase()

const getRelayModeTooltip = (treeNode) => (
  getRelayModeKey(treeNode) === 'ONO'
    ? tGlobal('plan.plan_card_tree.tooltip.relay_mode_keep_other')
    : tGlobal('plan.plan_card_tree.tooltip.relay_mode_cancel_other')
)

const getNodeLevel = (treeNode) => {
  const levelText = normalizeText(treeNode?.plan?.params?.level || '1')
  const levelMatch = levelText.match(/\d+/)
  const parsedLevel = Number.parseInt(levelMatch?.[0] || '1', 10)
  return Number.isFinite(parsedLevel) && parsedLevel > 0 ? parsedLevel : 1
}

const getNodeSortTime = (treeNode) => {
  const timestamp = new Date(treeNode?.plan?.creation_time || treeNode?.plan?.start_time || 0).getTime()
  return Number.isFinite(timestamp) ? timestamp : 0
}

const compareGraphRowNodes = (leftItem, rightItem) => {
  const timeDiff = getNodeSortTime(leftItem.node) - getNodeSortTime(rightItem.node)
  if (timeDiff !== 0) return timeDiff
  return leftItem.order - rightItem.order
}

const getChildEntries = (treeNode) => {
  const children = treeNode?.children || {}
  if (!treeNode?.isHandoff) {
    return [...(children.all || []), ...(children.relayA || []), ...(children.relayB || [])].map(
      (childNode) => ({
        childNode,
        conditionKey: 'all',
        sourceAnchors: [{ kind: 'plan' }],
      }),
    )
  }
  return [
    ...(children.all || []).map((childNode) => ({
      childNode,
      conditionKey: 'all',
      sourceAnchors: [
        { kind: 'relay', role: 'relayA' },
        { kind: 'relay', role: 'relayB' },
      ],
    })),
    ...(children.relayA || []).map((childNode) => ({
      childNode,
      conditionKey: 'relayA',
      sourceAnchors: [{ kind: 'relay', role: 'relayA' }],
    })),
    ...(children.relayB || []).map((childNode) => ({
      childNode,
      conditionKey: 'relayB',
      sourceAnchors: [{ kind: 'relay', role: 'relayB' }],
    })),
  ]
}

const buildTreeGraph = (rootNode) => {
  const nodeItems = []
  const edgeItems = []
  const visitedPlanIds = new Set()

  const visitNode = (treeNode) => {
    const planId = getNodePlanId(treeNode)
    if (!planId) return

    if (!visitedPlanIds.has(planId)) {
      visitedPlanIds.add(planId)
      nodeItems.push({
        key: treeNode?.key || `plan:${planId}`,
        planId,
        level: getNodeLevel(treeNode),
        order: nodeItems.length,
        node: treeNode,
      })
    }

    getChildEntries(treeNode).forEach((childEntry) => {
      const childPlanId = getNodePlanId(childEntry.childNode)
      if (childPlanId && childPlanId !== planId && childEntry.sourceAnchors?.length) {
        edgeItems.push({
          key: `${planId}:${childPlanId}:${childEntry.conditionKey}`,
          sourcePlanId: planId,
          targetPlanId: childPlanId,
          sourceAnchors: childEntry.sourceAnchors,
          prereqTrigger: childEntry.childNode?.prereqTrigger || null,
        })
      }
      if (childPlanId && !visitedPlanIds.has(childPlanId)) visitNode(childEntry.childNode)
    })
  }

  visitNode(rootNode)

  const rowMap = new Map()
  nodeItems.forEach((nodeItem) => {
    if (!rowMap.has(nodeItem.level)) rowMap.set(nodeItem.level, [])
    rowMap.get(nodeItem.level).push(nodeItem)
  })

  const rows = [...rowMap.entries()]
    .sort(([leftLevel], [rightLevel]) => leftLevel - rightLevel)
    .map(([level, nodes]) => ({
      key: `level:${level}`,
      level,
      nodes: [...nodes].sort(compareGraphRowNodes),
    }))

  return { rows, edges: edgeItems }
}

const treeGraph = computed(() => buildTreeGraph(props.node))
const graphRows = computed(() => treeGraph.value.rows)
const graphEdges = computed(() => treeGraph.value.edges)
const hasGraphRows = computed(() => graphRows.value.length > 0)

const stableHash = (value) => {
  const text = normalizeText(value)
  let hash = 0
  for (let index = 0; index < text.length; index += 1) {
    hash = ((hash << 5) - hash + text.charCodeAt(index)) | 0
  }
  return Math.abs(hash)
}

const getPlanControlSourceKey = (planId) => `plan:${planId}`

const getRelayControlSourceKey = (planId, role) => `relay:${getRelayAnchorKey(planId, role)}`

const getControlTargetKey = (target) => normalizeText(target?.key || target?.id || target?.displayId)

const getControlTargetAnchorKey = (sourceKey, target) => (
  `${sourceKey}:target:${getControlTargetKey(target)}`
)

const normalizeSlotIndex = (value) => {
  const parsed = Number.parseInt(value, 10)
  return Number.isFinite(parsed) ? parsed : null
}

const getBalancedControlSide = (targets, parentKey, target) => {
  const targetKey = getControlTargetKey(target)
  const safeTargets = Array.isArray(targets) ? targets : []
  if (safeTargets.length <= 1) {
    return stableHash(`${parentKey}:${targetKey}`) % 2 === 0 ? 'left' : 'right'
  }

  const randomizedTargets = [...safeTargets].sort((leftTarget, rightTarget) => (
    stableHash(`${parentKey}:${getControlTargetKey(leftTarget)}`)
      - stableHash(`${parentKey}:${getControlTargetKey(rightTarget)}`)
  ))
  const targetIndex = Math.max(0, randomizedTargets.findIndex(
    (item) => getControlTargetKey(item) === targetKey,
  ))
  return targetIndex % 2 === 0 ? 'left' : 'right'
}

const getPlanControlSide = (row, rowNode, target) => {
  const rowNodes = Array.isArray(row?.nodes) ? row.nodes : []
  const nodeIndex = rowNodes.findIndex((item) => item.planId === rowNode?.planId)
  const hasLeftSibling = nodeIndex > 0
  const hasRightSibling = nodeIndex >= 0 && nodeIndex < rowNodes.length - 1
  if (hasLeftSibling && !hasRightSibling) return 'right'
  if (!hasLeftSibling && hasRightSibling) return 'left'
  return getBalancedControlSide(rowNode?.node?.planControlTargets, rowNode?.planId, target)
}

const getPlanControlTargetsBySide = (row, rowNode, side) => (
  (rowNode?.node?.planControlTargets || []).filter(
    (target) => getPlanControlSide(row, rowNode, target) === side,
  )
)

const forwardNodeLeave = () => emit('node-leave')

const handleNodeEnter = (payload) => {
  if (!payload) return
  emit('node-enter', payload)
}

const handlePlanClick = (treeNode) => {
  const planId = getNodePlanId(treeNode)
  if (!planId) return
  if (isHeadConfigurable(treeNode)) {
    emit('configure-relay', { planId, role: 'head' })
    return
  }
  emit('toggle-plan', planId)
}

const handleRelayClick = (rowNode, role) => {
  const planId = normalizeText(rowNode?.planId)
  if (!planId) return
  const relayNode = getRelayNode(rowNode, role)
  const taskId = normalizeText(relayNode?.taskId)
  if (taskId) {
    emit('toggle-relay-task', { planId, role, taskId })
    return
  }
  if (!isRelayConfigurable(rowNode, role)) return
  emit('configure-relay', { planId, role })
}

const normalizeTooltipSections = (sections) => (
  (Array.isArray(sections) ? sections : [])
    .map((section) => ({
      rows: (Array.isArray(section?.rows) ? section.rows : [])
        .map((row) => ({
          label: normalizeText(row?.label),
          value: normalizeText(row?.value),
        }))
        .filter((row) => row.label || row.value),
    }))
    .filter((section) => section.rows.length > 0)
)

const showFloatingTooltip = (event, tooltip) => {
  const text = normalizeText(tooltip?.text || tooltip)
  const sections = normalizeTooltipSections(tooltip?.sections)
  if (!text) return
  const targetRect = event?.currentTarget?.getBoundingClientRect?.()
  if (!targetRect) return
  floatingTooltip.value = {
    visible: true,
    text,
    sections,
    left: targetRect.left + targetRect.width / 2,
    top: targetRect.top - 7,
  }
}

const hideFloatingTooltip = () => {
  floatingTooltip.value = { ...floatingTooltip.value, visible: false, sections: [] }
}

const getNodeIdClass = (lightClass) => ({
  'is-failed': lightClass === 'failed',
  'is-cancelled': lightClass === 'cancelled',
})

const getPlanNodeHighlightClass = (planId) => {
  const normalizedPlanId = normalizeText(planId)
  if (!normalizedPlanId || normalizedPlanId !== normalizeText(props.highlightedPlanId)) return {}
  const isCyanTone = normalizeText(props.highlightTone).toLowerCase() === 'cyan'
  return {
    'is-highlighted-gold': !isCyanTone,
    'is-highlighted-cyan': isCyanTone,
  }
}

const getPlanNodeClass = (planId) => ({
  'is-selected': props.selectedPlanId === normalizeText(planId),
  ...getPlanNodeHighlightClass(planId),
})

const normalizedHighlightedRelayRoleSet = computed(() => new Set(
  (Array.isArray(props.highlightedRelayRoles) ? props.highlightedRelayRoles : [])
    .map((role) => normalizeText(role).toLowerCase())
    .filter(Boolean),
))

const CONTROLLED_ROUTE_MARGIN = 13
const CONTROLLED_ROUTE_EXIT_LENGTH = 12
const CONTROLLED_ROUTE_OUTER_PADDING = 22
const CONTROLLED_ROUTE_CORNER_RADIUS = 18

const getRelayNodeHighlightClass = (planId, role) => {
  const normalizedPlanId = normalizeText(planId)
  const normalizedRole = normalizeText(role).toLowerCase()
  if (
    !normalizedPlanId
    || normalizedPlanId !== normalizeText(props.highlightedPlanId)
    || !normalizedHighlightedRelayRoleSet.value.has(normalizedRole)
  ) {
    return {}
  }
  const isCyanTone = normalizeText(props.highlightTone).toLowerCase() === 'cyan'
  return {
    'is-highlighted-gold': !isCyanTone,
    'is-highlighted-cyan': isCyanTone,
  }
}

const getRelayNodeTaskHighlightClass = (rowNode, role) => {
  const relayNode = getRelayNode(rowNode, role)
  const relayTaskId = normalizeText(relayNode?.taskId)
  const highlightedTaskId = normalizeText(props.highlightedTaskId)
  if (!relayTaskId || !highlightedTaskId || relayTaskId !== highlightedTaskId) return {}
  const isCyanTone = normalizeText(props.highlightedTaskTone).toLowerCase() === 'cyan'
  return {
    'is-highlighted-gold': !isCyanTone,
    'is-highlighted-cyan': isCyanTone,
  }
}

const getRelayNodeClass = (rowNode, role) => ({
  'is-clickable': isRelayNodeClickable(rowNode, role),
  'is-configurable': isRelayConfigurable(rowNode, role),
  'is-disabled-configure': !isRelayNodeClickable(rowNode, role),
  'is-highlighted-gold': isRelayEditingActive(rowNode, role),
  ...getRelayNodeHighlightClass(rowNode?.planId, role),
  ...getRelayNodeTaskHighlightClass(rowNode, role),
})

const isRelayEditingActive = (rowNode, role) => {
  const activeContext = props.activeContext
  if (!activeContext) return false
  const normalizedPlanId = normalizeText(rowNode?.planId)
  if (!normalizedPlanId || normalizedPlanId !== normalizeText(activeContext.planId)) return false
  const targetSlotIndex = role === 'relayA' ? 1 : role === 'relayB' ? 2 : -1
  return Number(activeContext.slotIndex) === targetSlotIndex
}

const getRelayAnchorKey = (planId, role) => `${planId}:${role}`

const collectAnchorElements = (graphRoot, selector, attributeName) => {
  const anchorElements = new Map()
  graphRoot.querySelectorAll(selector).forEach((element) => {
    const anchorKey = normalizeText(element.getAttribute(attributeName))
    if (anchorKey) anchorElements.set(anchorKey, element)
  })
  return anchorElements
}

const areLineSegmentsEqual = (leftSegments, rightSegments) => {
  if (leftSegments.length !== rightSegments.length) return false
  return leftSegments.every((leftSegment, index) => {
    const rightSegment = rightSegments[index]
    return leftSegment.key === rightSegment.key
      && leftSegment.sourceX === rightSegment.sourceX
      && leftSegment.sourceY === rightSegment.sourceY
      && leftSegment.targetX === rightSegment.targetX
      && leftSegment.targetY === rightSegment.targetY
      && Boolean(leftSegment.isActivated) === Boolean(rightSegment.isActivated)
  })
}

const isActivatedEdgeSource = (edgeItem, sourceAnchor) => {
  const trigger = edgeItem?.prereqTrigger
  if (!trigger || normalizeText(trigger.parentPlanId) !== normalizeText(edgeItem?.sourcePlanId)) return false
  const source = normalizeText(trigger.source).toLowerCase()
  const condition = normalizeText(trigger.condition).toUpperCase()
  if (sourceAnchor.kind === 'plan') {
    return source === 'plan'
  }
  if (sourceAnchor.role === 'relayA') {
    if (condition === 'PLAN_COMPLETED' && source === 'plan') return true
    return source === 'relay_a' || source === 'both'
  }
  if (sourceAnchor.role === 'relayB') {
    if (condition === 'PLAN_COMPLETED' && source === 'plan') return true
    return source === 'relay_b' || source === 'both'
  }
  return false
}

const arePathSegmentsEqual = (leftSegments, rightSegments) => {
  if (leftSegments.length !== rightSegments.length) return false
  return leftSegments.every((leftSegment, index) => {
    const rightSegment = rightSegments[index]
    return leftSegment.key === rightSegment.key && leftSegment.path === rightSegment.path
  })
}

const getRelativeRect = (element, rootRect) => {
  const rect = element.getBoundingClientRect()
  return {
    left: rect.left - rootRect.left,
    top: rect.top - rootRect.top,
    right: rect.right - rootRect.left,
    bottom: rect.bottom - rootRect.top,
    width: rect.width,
    height: rect.height,
    centerX: rect.left - rootRect.left + rect.width / 2,
    centerY: rect.top - rootRect.top + rect.height / 2,
  }
}

const getGraphTargetAnchorLookup = () => {
  const taskAnchors = new Map()

  graphRows.value.forEach((row) => {
    row.nodes.forEach((rowNode) => {
      const planId = normalizeText(rowNode?.planId)
      if (!planId) return

      ;(rowNode?.node?.planTaskIds || []).forEach((taskId) => {
        const normalizedTaskId = normalizeText(taskId)
        if (normalizedTaskId) taskAnchors.set(normalizedTaskId, { kind: 'plan', key: planId })
      })

      if (!rowNode?.node?.isHandoff) return
      ;['relayA', 'relayB'].forEach((role) => {
        const relayNode = rowNode.node[role]
        const relayAnchorKey = getRelayAnchorKey(planId, role)
        const relayTaskIds = [relayNode?.taskId, ...(relayNode?.taskIds || [])]
        relayTaskIds.forEach((taskId) => {
          const normalizedTaskId = normalizeText(taskId)
          if (normalizedTaskId) {
            taskAnchors.set(normalizedTaskId, { kind: 'relay', key: relayAnchorKey })
          }
        })
      })
    })
  })

  return taskAnchors
}

const getGraphControlNodeLookup = () => {
  const controlNodes = new Map()

  graphRows.value.forEach((row) => {
    row.nodes.forEach((rowNode) => {
      const planId = normalizeText(rowNode?.planId)
      if (!planId) return

      ;(rowNode?.node?.planControlTargets || []).forEach((controlNode) => {
        const sourceKey = getPlanControlSourceKey(planId)
        controlNodes.set(getControlTargetAnchorKey(sourceKey, controlNode), controlNode)
      })

      if (!rowNode?.node?.isHandoff) return
      ;[
        ['relayA', rowNode.node.relayAControlTargets],
        ['relayB', rowNode.node.relayBControlTargets],
      ].forEach(([role, controlTargets]) => {
        const sourceKey = getRelayControlSourceKey(planId, role)
        ;(controlTargets || []).forEach((controlNode) => {
          controlNodes.set(getControlTargetAnchorKey(sourceKey, controlNode), controlNode)
        })
      })
    })
  })

  return controlNodes
}

const resolveControlledTargetAnchor = (
  controlledTarget,
  targetAnchorLookup,
  planAnchorElements,
  relayAnchorElements,
) => {
  const targetId = normalizeText(controlledTarget?.id)
  if (!targetId) return null

  const targetScope = normalizeText(controlledTarget?.scope).toUpperCase()
  if (targetScope === 'PLAN' && planAnchorElements.has(targetId)) {
    return { kind: 'plan', key: targetId }
  }

  const targetPlanId = normalizeText(controlledTarget?.targetPlanId)
  const targetSlotIndex = normalizeSlotIndex(controlledTarget?.targetSlotIndex)
  if (targetPlanId) {
    if (targetSlotIndex === 1) {
      const relayAnchorKey = getRelayAnchorKey(targetPlanId, 'relayA')
      if (relayAnchorElements.has(relayAnchorKey)) return { kind: 'relay', key: relayAnchorKey }
    }
    if (targetSlotIndex === 2) {
      const relayAnchorKey = getRelayAnchorKey(targetPlanId, 'relayB')
      if (relayAnchorElements.has(relayAnchorKey)) return { kind: 'relay', key: relayAnchorKey }
    }
    if (planAnchorElements.has(targetPlanId)) return { kind: 'plan', key: targetPlanId }
  }

  const matchedAnchor = targetAnchorLookup.get(targetId)
  if (matchedAnchor) return matchedAnchor
  if (planAnchorElements.has(targetId)) return { kind: 'plan', key: targetId }
  return null
}

const getControlledTargetElement = (anchor, planAnchorElements, relayAnchorElements) => {
  if (!anchor) return null
  return anchor.kind === 'relay'
    ? relayAnchorElements.get(anchor.key)
    : planAnchorElements.get(anchor.key)
}

const getClosestCornerPoint = (targetRect, sourceX, sourceY, preferredDirectionX) => {
  const corners = [
    { x: targetRect.left, y: targetRect.top, vectorX: -1, vectorY: -1 },
    { x: targetRect.right, y: targetRect.top, vectorX: 1, vectorY: -1 },
    { x: targetRect.left, y: targetRect.bottom, vectorX: -1, vectorY: 1 },
    { x: targetRect.right, y: targetRect.bottom, vectorX: 1, vectorY: 1 },
  ]
  const preferredCorners = corners.filter((corner) => corner.vectorX === preferredDirectionX)
  const candidates = preferredCorners.length ? preferredCorners : corners

  return candidates.reduce((bestCorner, corner) => {
    if (!bestCorner) return corner
    const bestDistance = Math.hypot(bestCorner.x - sourceX, bestCorner.y - sourceY)
    const nextDistance = Math.hypot(corner.x - sourceX, corner.y - sourceY)
    return nextDistance < bestDistance ? corner : bestCorner
  }, null)
}

const buildGraphObstacleRects = (rootRect, anchorMaps) => {
  const obstacleRects = []
  anchorMaps.forEach((anchorMap) => {
    anchorMap.forEach((element) => {
      const rect = getRelativeRect(element, rootRect)
      obstacleRects.push({
        element,
        left: rect.left - CONTROLLED_ROUTE_MARGIN,
        top: rect.top - CONTROLLED_ROUTE_MARGIN,
        right: rect.right + CONTROLLED_ROUTE_MARGIN,
        bottom: rect.bottom + CONTROLLED_ROUTE_MARGIN,
      })
    })
  })
  return obstacleRects
}

const roundRouteCoordinate = (value) => Number(value.toFixed(2))

const isPointInsideObstacle = (point, obstacle) => (
  point.x > obstacle.left
  && point.x < obstacle.right
  && point.y > obstacle.top
  && point.y < obstacle.bottom
)

const doesSegmentHitObstacle = (startPoint, endPoint, obstacle) => {
  if (Math.abs(startPoint.x - endPoint.x) < 0.01) {
    const minY = Math.min(startPoint.y, endPoint.y)
    const maxY = Math.max(startPoint.y, endPoint.y)
    return startPoint.x > obstacle.left
      && startPoint.x < obstacle.right
      && maxY > obstacle.top
      && minY < obstacle.bottom
  }

  if (Math.abs(startPoint.y - endPoint.y) < 0.01) {
    const minX = Math.min(startPoint.x, endPoint.x)
    const maxX = Math.max(startPoint.x, endPoint.x)
    return startPoint.y > obstacle.top
      && startPoint.y < obstacle.bottom
      && maxX > obstacle.left
      && minX < obstacle.right
  }

  return false
}

const isRouteSegmentClear = (startPoint, endPoint, obstacles) => (
  !obstacles.some((obstacle) => doesSegmentHitObstacle(startPoint, endPoint, obstacle))
)

const compactRoutePoints = (points) => {
  const compactedPoints = []
  points.forEach((point) => {
    const previousPoint = compactedPoints[compactedPoints.length - 1]
    if (previousPoint && previousPoint.x === point.x && previousPoint.y === point.y) return
    compactedPoints.push(point)
  })

  let index = 1
  while (index < compactedPoints.length - 1) {
    const previousPoint = compactedPoints[index - 1]
    const currentPoint = compactedPoints[index]
    const nextPoint = compactedPoints[index + 1]
    const isSameHorizontal = previousPoint.y === currentPoint.y && currentPoint.y === nextPoint.y
    const isSameVertical = previousPoint.x === currentPoint.x && currentPoint.x === nextPoint.x
    if (isSameHorizontal || isSameVertical) compactedPoints.splice(index, 1)
    else index += 1
  }
  return compactedPoints
}

const buildOrthogonalRoutePoints = ({ startPoint, endPoint, obstacles, svgSize }) => {
  const xCoordinates = new Set()
  const yCoordinates = new Set()
  const addX = (value) => Number.isFinite(value) && xCoordinates.add(roundRouteCoordinate(value))
  const addY = (value) => Number.isFinite(value) && yCoordinates.add(roundRouteCoordinate(value))

  addX(startPoint.x)
  addX(endPoint.x)
  addY(startPoint.y)
  addY(endPoint.y)

  const minRouteX = Math.min(0, startPoint.x, endPoint.x, ...obstacles.map((obstacle) => obstacle.left))
    - CONTROLLED_ROUTE_OUTER_PADDING
  const maxRouteX = Math.max(svgSize.width, startPoint.x, endPoint.x, ...obstacles.map((obstacle) => obstacle.right))
    + CONTROLLED_ROUTE_OUTER_PADDING
  const minRouteY = Math.min(0, startPoint.y, endPoint.y, ...obstacles.map((obstacle) => obstacle.top))
    - CONTROLLED_ROUTE_OUTER_PADDING
  const maxRouteY = Math.max(svgSize.height, startPoint.y, endPoint.y, ...obstacles.map((obstacle) => obstacle.bottom))
    + CONTROLLED_ROUTE_OUTER_PADDING

  addX(minRouteX)
  addX(maxRouteX)
  addY(minRouteY)
  addY(maxRouteY)

  obstacles.forEach((obstacle) => {
    addX(obstacle.left)
    addX(obstacle.right)
    addY(obstacle.top)
    addY(obstacle.bottom)
  })

  const xs = [...xCoordinates].sort((left, right) => left - right)
  const ys = [...yCoordinates].sort((left, right) => left - right)
  const startXIndex = xs.indexOf(roundRouteCoordinate(startPoint.x))
  const startYIndex = ys.indexOf(roundRouteCoordinate(startPoint.y))
  const endXIndex = xs.indexOf(roundRouteCoordinate(endPoint.x))
  const endYIndex = ys.indexOf(roundRouteCoordinate(endPoint.y))
  if (startXIndex < 0 || startYIndex < 0 || endXIndex < 0 || endYIndex < 0) return null

  const getNodeKey = (xIndex, yIndex) => `${xIndex}:${yIndex}`
  const getPoint = (xIndex, yIndex) => ({ x: xs[xIndex], y: ys[yIndex] })
  const startKey = getNodeKey(startXIndex, startYIndex)
  const endKey = getNodeKey(endXIndex, endYIndex)
  const distances = new Map([[startKey, 0]])
  const previousNodes = new Map()
  const queue = [{ xIndex: startXIndex, yIndex: startYIndex, key: startKey, cost: 0 }]
  const visitedKeys = new Set()
  const directions = [
    { xStep: 1, yStep: 0 },
    { xStep: -1, yStep: 0 },
    { xStep: 0, yStep: 1 },
    { xStep: 0, yStep: -1 },
  ]

  while (queue.length) {
    queue.sort((left, right) => left.cost - right.cost)
    const currentNode = queue.shift()
    if (!currentNode || visitedKeys.has(currentNode.key)) continue
    visitedKeys.add(currentNode.key)
    if (currentNode.key === endKey) break

    const currentPoint = getPoint(currentNode.xIndex, currentNode.yIndex)
    directions.forEach((direction) => {
      const nextXIndex = currentNode.xIndex + direction.xStep
      const nextYIndex = currentNode.yIndex + direction.yStep
      if (nextXIndex < 0 || nextXIndex >= xs.length || nextYIndex < 0 || nextYIndex >= ys.length) return

      const nextKey = getNodeKey(nextXIndex, nextYIndex)
      if (visitedKeys.has(nextKey)) return
      const nextPoint = getPoint(nextXIndex, nextYIndex)
      if (
        nextKey !== endKey
        && nextKey !== startKey
        && obstacles.some((obstacle) => isPointInsideObstacle(nextPoint, obstacle))
      ) {
        return
      }
      if (!isRouteSegmentClear(currentPoint, nextPoint, obstacles)) return

      const nextCost = currentNode.cost + Math.hypot(nextPoint.x - currentPoint.x, nextPoint.y - currentPoint.y)
      if (nextCost >= (distances.get(nextKey) ?? Number.POSITIVE_INFINITY)) return
      distances.set(nextKey, nextCost)
      previousNodes.set(nextKey, currentNode.key)
      queue.push({ xIndex: nextXIndex, yIndex: nextYIndex, key: nextKey, cost: nextCost })
    })
  }

  if (!distances.has(endKey)) return null

  const routeKeys = []
  let currentKey = endKey
  while (currentKey) {
    routeKeys.push(currentKey)
    if (currentKey === startKey) break
    currentKey = previousNodes.get(currentKey)
  }
  if (routeKeys[routeKeys.length - 1] !== startKey) return null

  return compactRoutePoints(routeKeys.reverse().map((key) => {
    const [xIndex, yIndex] = key.split(':').map((value) => Number.parseInt(value, 10))
    return getPoint(xIndex, yIndex)
  }))
}

const getPointDistance = (startPoint, endPoint) => Math.hypot(
  endPoint.x - startPoint.x,
  endPoint.y - startPoint.y,
)

const getUnitVector = (startPoint, endPoint) => {
  const distance = getPointDistance(startPoint, endPoint)
  if (distance < 0.01) return { x: 0, y: 0 }
  return {
    x: (endPoint.x - startPoint.x) / distance,
    y: (endPoint.y - startPoint.y) / distance,
  }
}

const areRoutePointsCollinear = (previousPoint, currentPoint, nextPoint) => {
  const incomingVector = getUnitVector(previousPoint, currentPoint)
  const outgoingVector = getUnitVector(currentPoint, nextPoint)
  return Math.abs(incomingVector.x - outgoingVector.x) < 0.01
    && Math.abs(incomingVector.y - outgoingVector.y) < 0.01
}

const pointsToSvgPath = (points) => {
  const routePoints = compactRoutePoints(points)
  if (routePoints.length <= 2) {
    return routePoints
      .map((point, index) => `${index === 0 ? 'M' : 'L'} ${point.x.toFixed(2)} ${point.y.toFixed(2)}`)
      .join(' ')
  }

  let path = `M ${routePoints[0].x.toFixed(2)} ${routePoints[0].y.toFixed(2)}`
  for (let index = 1; index < routePoints.length - 1; index += 1) {
    const previousPoint = routePoints[index - 1]
    const currentPoint = routePoints[index]
    const nextPoint = routePoints[index + 1]
    const incomingLength = getPointDistance(previousPoint, currentPoint)
    const outgoingLength = getPointDistance(currentPoint, nextPoint)
    if (
      incomingLength < 1
      || outgoingLength < 1
      || areRoutePointsCollinear(previousPoint, currentPoint, nextPoint)
    ) {
      path += ` L ${currentPoint.x.toFixed(2)} ${currentPoint.y.toFixed(2)}`
      continue
    }

    const radius = Math.min(
      CONTROLLED_ROUTE_CORNER_RADIUS,
      incomingLength * 0.45,
      outgoingLength * 0.45,
    )
    const incomingVector = getUnitVector(previousPoint, currentPoint)
    const outgoingVector = getUnitVector(currentPoint, nextPoint)
    const beforeCornerPoint = {
      x: currentPoint.x - incomingVector.x * radius,
      y: currentPoint.y - incomingVector.y * radius,
    }
    const afterCornerPoint = {
      x: currentPoint.x + outgoingVector.x * radius,
      y: currentPoint.y + outgoingVector.y * radius,
    }

    path += ` L ${beforeCornerPoint.x.toFixed(2)} ${beforeCornerPoint.y.toFixed(2)}`
    path += ` Q ${currentPoint.x.toFixed(2)} ${currentPoint.y.toFixed(2)}`
    path += ` ${afterCornerPoint.x.toFixed(2)} ${afterCornerPoint.y.toFixed(2)}`
  }

  const endPoint = routePoints[routePoints.length - 1]
  path += ` L ${endPoint.x.toFixed(2)} ${endPoint.y.toFixed(2)}`
  return path
}

const buildFallbackControlledArcPath = ({ sourceX, sourceY, targetCorner, exitDirectionX, index }) => {
  const deltaX = targetCorner.x - sourceX
  const deltaY = targetCorner.y - sourceY
  const distance = Math.max(1, Math.hypot(deltaX, deltaY))
  const bend = Math.min(150, Math.max(46, distance * 0.52))
  const spread = (index % 2 === 0 ? 1 : -1) * Math.ceil(index / 2) * 7
  const routeX = exitDirectionX > 0
    ? Math.max(sourceX, targetCorner.x) + bend
    : Math.min(sourceX, targetCorner.x) - bend
  const routeY = sourceY + deltaY * 0.5 + spread
  const sourceControlX = sourceX + exitDirectionX * bend * 0.62
  const targetControlX = targetCorner.x + exitDirectionX * bend * 0.62

  return `M ${sourceX.toFixed(2)} ${sourceY.toFixed(2)}`
    + ` C ${sourceControlX.toFixed(2)} ${sourceY.toFixed(2)}`
    + ` ${routeX.toFixed(2)} ${(sourceY + spread).toFixed(2)}`
    + ` ${routeX.toFixed(2)} ${routeY.toFixed(2)}`
    + ` C ${routeX.toFixed(2)} ${(targetCorner.y + spread).toFixed(2)}`
    + ` ${targetControlX.toFixed(2)} ${targetCorner.y.toFixed(2)}`
    + ` ${targetCorner.x.toFixed(2)} ${targetCorner.y.toFixed(2)}`
}

const buildControlledAvoidancePath = ({
  sourceX,
  sourceY,
  targetCorner,
  exitDirectionX,
  index,
  obstacles,
  svgSize: routeSvgSize,
}) => {
  const sourceExitPoint = {
    x: sourceX + exitDirectionX * CONTROLLED_ROUTE_EXIT_LENGTH,
    y: sourceY,
  }
  const targetApproachPoint = {
    x: targetCorner.x + targetCorner.vectorX * CONTROLLED_ROUTE_EXIT_LENGTH,
    y: targetCorner.y + targetCorner.vectorY * CONTROLLED_ROUTE_EXIT_LENGTH,
  }
  const routePoints = buildOrthogonalRoutePoints({
    startPoint: sourceExitPoint,
    endPoint: targetApproachPoint,
    obstacles,
    svgSize: routeSvgSize,
  })
  if (!routePoints) {
    return buildFallbackControlledArcPath({ sourceX, sourceY, targetCorner, exitDirectionX, index })
  }

  return pointsToSvgPath(compactRoutePoints([
    { x: sourceX, y: sourceY },
    ...routePoints,
    { x: targetCorner.x, y: targetCorner.y },
  ]))
}

const buildControlWavePath = ({ sourceX, sourceY, targetX, targetY }) => {
  const deltaX = targetX - sourceX
  const deltaY = targetY - sourceY
  const length = Math.hypot(deltaX, deltaY)
  if (length < 1) return `M ${sourceX} ${sourceY} L ${targetX} ${targetY}`

  const normalX = -deltaY / length
  const normalY = deltaX / length
  const halfWaveCount = Math.max(10, Math.round(length / 5))
  const amplitude = Math.min(2, Math.max(1.25, length * 0.045))
  const getBasePoint = (progress) => ({
    x: sourceX + deltaX * progress,
    y: sourceY + deltaY * progress,
  })
  const getWavePoint = (progress, direction) => {
    const basePoint = getBasePoint(progress)
    return {
      x: basePoint.x + normalX * amplitude * direction,
      y: basePoint.y + normalY * amplitude * direction,
    }
  }

  let path = `M ${sourceX.toFixed(2)} ${sourceY.toFixed(2)}`
  for (let index = 0; index < halfWaveCount; index += 1) {
    const startProgress = index / halfWaveCount
    const endProgress = (index + 1) / halfWaveCount
    const controlProgressA = startProgress + (endProgress - startProgress) * 0.34
    const controlProgressB = startProgress + (endProgress - startProgress) * 0.66
    const direction = index % 2 === 0 ? 1 : -1
    const controlPointA = getWavePoint(controlProgressA, direction)
    const controlPointB = getWavePoint(controlProgressB, direction)
    const endPoint = getBasePoint(endProgress)
    path += ` C ${controlPointA.x.toFixed(2)} ${controlPointA.y.toFixed(2)}`
    path += ` ${controlPointB.x.toFixed(2)} ${controlPointB.y.toFixed(2)}`
    path += ` ${endPoint.x.toFixed(2)} ${endPoint.y.toFixed(2)}`
  }
  return path
}

const scheduleLineUpdate = () => {
  void nextTick(() => {
    if (typeof window === 'undefined') {
      updateLineSegments()
      return
    }
    if (lineUpdateFrame) window.cancelAnimationFrame(lineUpdateFrame)
    lineUpdateFrame = window.requestAnimationFrame(() => {
      lineUpdateFrame = 0
      updateLineSegments()
    })
  })
}

const updateLineSegments = () => {
  const graphRoot = graphRootRef.value
  if (!graphRoot) {
    lineSegments.value = []
    controlWaveSegments.value = []
    controlledArcSegments.value = []
    svgSize.value = { width: 0, height: 0 }
    return
  }

  const rootRect = graphRoot.getBoundingClientRect()
  if (svgSize.value.width !== rootRect.width || svgSize.value.height !== rootRect.height) {
    svgSize.value = { width: rootRect.width, height: rootRect.height }
  }

  const planAnchorElements = collectAnchorElements(
    graphRoot,
    '[data-plan-anchor]',
    'data-plan-anchor',
  )
  const relayAnchorElements = collectAnchorElements(
    graphRoot,
    '[data-relay-anchor]',
    'data-relay-anchor',
  )
  const controlTargetElements = collectAnchorElements(
    graphRoot,
    '[data-control-target-anchor]',
    'data-control-target-anchor',
  )
  const controlSourceElements = new Map()
  planAnchorElements.forEach((element, planId) => {
    controlSourceElements.set(getPlanControlSourceKey(planId), element)
  })
  relayAnchorElements.forEach((element, relayKey) => {
    controlSourceElements.set(`relay:${relayKey}`, element)
  })

  const nextSegments = []
  graphEdges.value.forEach((edgeItem) => {
    const targetElement = planAnchorElements.get(edgeItem.targetPlanId)
    if (!targetElement) return

    const targetRect = targetElement.getBoundingClientRect()
    const targetX = targetRect.left - rootRect.left + targetRect.width / 2
    const targetY = targetRect.top - rootRect.top

    edgeItem.sourceAnchors.forEach((sourceAnchor) => {
      const sourceElement = sourceAnchor.kind === 'plan'
        ? planAnchorElements.get(edgeItem.sourcePlanId)
        : relayAnchorElements.get(getRelayAnchorKey(edgeItem.sourcePlanId, sourceAnchor.role))
      if (!sourceElement) return

      const sourceRect = sourceElement.getBoundingClientRect()
      nextSegments.push({
        key: `${edgeItem.key}:${sourceAnchor.kind}:${sourceAnchor.role || 'plan'}`,
        sourceX: sourceRect.left - rootRect.left + sourceRect.width / 2,
        sourceY: sourceRect.bottom - rootRect.top,
        targetX,
        targetY,
        isActivated: isActivatedEdgeSource(edgeItem, sourceAnchor),
      })
    })
  })

  if (!areLineSegmentsEqual(lineSegments.value, nextSegments)) lineSegments.value = nextSegments

  const nextControlWaveSegments = []
  const nextControlledArcSegments = []
  const targetAnchorLookup = getGraphTargetAnchorLookup()
  const controlNodeLookup = getGraphControlNodeLookup()
  const graphObstacleRects = buildGraphObstacleRects(rootRect, [
    planAnchorElements,
    relayAnchorElements,
    controlTargetElements,
  ])
  controlTargetElements.forEach((targetElement, controlTargetAnchor) => {
    const sourceKey = normalizeText(targetElement.getAttribute('data-control-source-key'))
    const side = normalizeText(targetElement.getAttribute('data-control-side')) === 'left'
      ? 'left'
      : 'right'
    const sourceElement = controlSourceElements.get(sourceKey)
    if (!sourceElement) return

    const sourceRect = sourceElement.getBoundingClientRect()
    const targetRect = targetElement.getBoundingClientRect()
    const sourceX = side === 'left'
      ? sourceRect.left - rootRect.left
      : sourceRect.right - rootRect.left
    const targetX = side === 'left'
      ? targetRect.right - rootRect.left
      : targetRect.left - rootRect.left
    const sourceY = sourceRect.top - rootRect.top + sourceRect.height / 2
    const targetY = targetRect.top - rootRect.top + targetRect.height / 2

    nextControlWaveSegments.push({
      key: controlTargetAnchor,
      path: buildControlWavePath({ sourceX, sourceY, targetX, targetY }),
    })

    const controlNode = controlNodeLookup.get(controlTargetAnchor)
    const controlledTargets = Array.isArray(controlNode?.controlledTargets)
      ? controlNode.controlledTargets
      : []
    if (!controlledTargets.length) return

    const controlRect = getRelativeRect(targetElement, rootRect)
    const exitDirectionX = side === 'left' ? -1 : 1
    const arcSourceX = side === 'left' ? controlRect.left : controlRect.right
    const arcSourceY = controlRect.centerY
    controlledTargets.forEach((controlledTarget, targetIndex) => {
      const targetAnchor = resolveControlledTargetAnchor(
        controlledTarget,
        targetAnchorLookup,
        planAnchorElements,
        relayAnchorElements,
      )
      const controlledTargetElement = getControlledTargetElement(
        targetAnchor,
        planAnchorElements,
        relayAnchorElements,
      )
      if (!controlledTargetElement || controlledTargetElement === targetElement) return

      const controlledTargetRect = getRelativeRect(controlledTargetElement, rootRect)
      const routeObstacles = graphObstacleRects.filter(
        (obstacle) => obstacle.element !== targetElement && obstacle.element !== controlledTargetElement,
      )
      const targetCorner = getClosestCornerPoint(
        controlledTargetRect,
        arcSourceX,
        arcSourceY,
        exitDirectionX,
      )
      if (!targetCorner) return

      nextControlledArcSegments.push({
        key: `${controlTargetAnchor}:controlled:${controlledTarget.key || controlledTarget.id}`,
        path: buildControlledAvoidancePath({
          sourceX: arcSourceX,
          sourceY: arcSourceY,
          targetCorner,
          exitDirectionX,
          index: targetIndex,
          obstacles: routeObstacles,
          svgSize: svgSize.value,
        }),
      })
    })
  })

  if (!arePathSegmentsEqual(controlWaveSegments.value, nextControlWaveSegments)) {
    controlWaveSegments.value = nextControlWaveSegments
  }
  if (!arePathSegmentsEqual(controlledArcSegments.value, nextControlledArcSegments)) {
    controlledArcSegments.value = nextControlledArcSegments
  }
}

watch(treeGraph, () => scheduleLineUpdate(), { deep: true, flush: 'post' })

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined') {
    graphResizeObserver = new ResizeObserver(() => scheduleLineUpdate())
    if (graphRootRef.value) graphResizeObserver.observe(graphRootRef.value)
  }
  if (typeof window !== 'undefined') window.addEventListener('resize', scheduleLineUpdate)
  scheduleLineUpdate()
})

onBeforeUnmount(() => {
  hideFloatingTooltip()
  if (lineUpdateFrame && typeof window !== 'undefined') window.cancelAnimationFrame(lineUpdateFrame)
  if (graphResizeObserver) graphResizeObserver.disconnect()
  if (typeof window !== 'undefined') window.removeEventListener('resize', scheduleLineUpdate)
})
</script>

<template>
  <div
    ref="graphRootRef"
    class="plan-tree-level-graph"
    :class="{ 'is-root': isRoot }"
  >
    <svg
      v-if="lineSegments.length || controlWaveSegments.length || controlledArcSegments.length"
      class="plan-tree-link-layer"
      :width="svgSize.width"
      :height="svgSize.height"
      :viewBox="`0 0 ${svgSize.width} ${svgSize.height}`"
      aria-hidden="true"
    >
      <defs v-if="controlledArcSegments.length">
        <marker
          :id="controlledArcArrowMarkerId"
          class="plan-tree-controlled-arc-arrow"
          viewBox="0 0 8 8"
          refX="8"
          refY="4"
          markerWidth="7"
          markerHeight="7"
          markerUnits="userSpaceOnUse"
          orient="auto"
          overflow="visible"
        >
          <path d="M 0 0 L 8 4 L 0 8 Z" />
        </marker>
      </defs>
      <line
        v-for="segment in lineSegments"
        :key="segment.key"
        :class="['plan-tree-link-line', { 'is-activated': segment.isActivated }]"
        :x1="segment.sourceX"
        :y1="segment.sourceY"
        :x2="segment.targetX"
        :y2="segment.targetY"
      />
      <path
        v-for="segment in controlWaveSegments"
        :key="segment.key"
        class="plan-tree-control-wave-line"
        :d="segment.path"
      />
      <path
        v-for="segment in controlledArcSegments"
        :key="segment.key"
        class="plan-tree-controlled-arc-line"
        :d="segment.path"
        :marker-end="`url(#${controlledArcArrowMarkerId})`"
      />
    </svg>

    <div v-if="hasGraphRows" class="plan-tree-level-rows">
      <div v-for="row in graphRows" :key="row.key" class="plan-tree-level-row">
        <div
          v-for="rowNode in row.nodes"
          :key="rowNode.key"
          class="plan-tree-level-node"
          :class="{ 'is-handoff': rowNode.node.isHandoff, 'is-gc': !rowNode.node.isHandoff }"
        >
          <div class="tree-node-payload">
            <div class="plan-tree-node__main-row">
              <div
                v-if="getPlanControlTargetsBySide(row, rowNode, 'left').length"
                class="tree-control-side-panel is-plan-control is-left"
              >
                <span
                  v-for="target in getPlanControlTargetsBySide(row, rowNode, 'left')"
                  :key="target.key"
                  class="plan-tree-graph-node plan-tree-graph-node--control"
                  :data-control-target-anchor="getControlTargetAnchorKey(getPlanControlSourceKey(rowNode.planId), target)"
                  :data-control-source-key="getPlanControlSourceKey(rowNode.planId)"
                  data-control-side="left"
                  :data-tooltip="target.tooltipText"
                  :aria-label="target.tooltipText"
                  @mouseenter="(event) => { showFloatingTooltip(event, target.tooltipData); handleNodeEnter(target.hoverTarget) }"
                  @mouseleave="() => { hideFloatingTooltip(); forwardNodeLeave() }"
                >
                  <span class="plan-tree-node-light" :class="`is-${target.lightClass}`"></span>
                  <span class="plan-tree-node-id" :class="getNodeIdClass(target.lightClass)">{{ target.displayId }}</span>
                </span>
              </div>

              <button
                :data-plan-anchor="rowNode.planId"
                type="button"
                class="plan-tree-graph-node plan-tree-graph-node--plan"
                :class="getPlanNodeClass(rowNode.planId)"
                :data-tooltip="rowNode.node.tooltipText"
                :aria-label="rowNode.node.tooltipText"
                @click.stop="handlePlanClick(rowNode.node)"
                @mouseenter="(event) => { showFloatingTooltip(event, rowNode.node.tooltipData); handleNodeEnter(rowNode.node.hoverTarget) }"
                @mouseleave="() => { hideFloatingTooltip(); forwardNodeLeave() }"
              >
                <span class="plan-tree-node-light" :class="`is-${rowNode.node.lightClass}`"></span>
                <span class="plan-tree-node-id" :class="getNodeIdClass(rowNode.node.lightClass)">{{ rowNode.node.displayId }}</span>
              </button>

              <div
                v-if="getPlanControlTargetsBySide(row, rowNode, 'right').length"
                class="tree-control-side-panel is-plan-control is-right"
              >
                <span
                  v-for="target in getPlanControlTargetsBySide(row, rowNode, 'right')"
                  :key="target.key"
                  class="plan-tree-graph-node plan-tree-graph-node--control"
                  :data-control-target-anchor="getControlTargetAnchorKey(getPlanControlSourceKey(rowNode.planId), target)"
                  :data-control-source-key="getPlanControlSourceKey(rowNode.planId)"
                  data-control-side="right"
                  :data-tooltip="target.tooltipText"
                  :aria-label="target.tooltipText"
                  @mouseenter="(event) => { showFloatingTooltip(event, target.tooltipData); handleNodeEnter(target.hoverTarget) }"
                  @mouseleave="() => { hideFloatingTooltip(); forwardNodeLeave() }"
                >
                  <span class="plan-tree-node-light" :class="`is-${target.lightClass}`"></span>
                  <span class="plan-tree-node-id" :class="getNodeIdClass(target.lightClass)">{{ target.displayId }}</span>
                </span>
              </div>
            </div>
          </div>

          <div v-if="rowNode.node.isHandoff" class="tree-handoff-relay-block">
            <div class="tree-handoff-internal-fork" aria-hidden="true">
              <span class="tree-handoff-fork-stem"></span>
              <span class="tree-handoff-fork-rail"></span>
              <span class="tree-handoff-fork-drop is-left"></span>
              <span class="tree-handoff-fork-drop is-right"></span>
            </div>
            <div
              class="tree-relay-badge"
              :class="{ 'is-ono': getRelayModeKey(rowNode.node) === 'ONO' }"
              :data-tooltip="getRelayModeTooltip(rowNode.node)"
              :aria-label="getRelayModeTooltip(rowNode.node)"
              @mouseenter="(event) => showFloatingTooltip(event, getRelayModeTooltip(rowNode.node))"
              @mouseleave="hideFloatingTooltip"
            >
              {{ rowNode.node.relayModeText }}
            </div>
            <div class="tree-relay-row">
              <div class="tree-relay-stack">
                <div
                  v-if="rowNode.node.relayAControlTargets?.length"
                  class="tree-control-side-panel is-relay-control is-left"
                >
                  <span
                    v-for="target in rowNode.node.relayAControlTargets"
                    :key="target.key"
                    class="plan-tree-graph-node plan-tree-graph-node--control"
                    :data-control-target-anchor="getControlTargetAnchorKey(getRelayControlSourceKey(rowNode.planId, 'relayA'), target)"
                    :data-control-source-key="getRelayControlSourceKey(rowNode.planId, 'relayA')"
                    data-control-side="left"
                    :data-tooltip="target.tooltipText"
                    :aria-label="target.tooltipText"
                    @mouseenter="(event) => { showFloatingTooltip(event, target.tooltipData); handleNodeEnter(target.hoverTarget) }"
                    @mouseleave="() => { hideFloatingTooltip(); forwardNodeLeave() }"
                  >
                    <span class="plan-tree-node-light" :class="`is-${target.lightClass}`"></span>
                    <span class="plan-tree-node-id" :class="getNodeIdClass(target.lightClass)">{{ target.displayId }}</span>
                  </span>
                </div>

                <span
                  :data-relay-anchor="getRelayAnchorKey(rowNode.planId, 'relayA')"
                  class="plan-tree-graph-node plan-tree-graph-node--relay"
                  :class="getRelayNodeClass(rowNode, 'relayA')"
                  :data-tooltip="rowNode.node.relayA?.tooltipText"
                  :aria-label="rowNode.node.relayA?.tooltipText"
                  @click.stop="handleRelayClick(rowNode, 'relayA')"
                  @mouseenter="(event) => { showFloatingTooltip(event, rowNode.node.relayA?.tooltipData); handleNodeEnter(rowNode.node.relayA?.hoverTarget) }"
                  @mouseleave="() => { hideFloatingTooltip(); forwardNodeLeave() }"
                >
                  <span class="plan-tree-node-light" :class="`is-${rowNode.node.relayA?.lightClass}`"></span>
                  <span class="plan-tree-node-id" :class="getNodeIdClass(rowNode.node.relayA?.lightClass)">{{ rowNode.node.relayA?.displayId }}</span>
                </span>
              </div>

              <div class="tree-relay-stack">
                <span
                  :data-relay-anchor="getRelayAnchorKey(rowNode.planId, 'relayB')"
                  class="plan-tree-graph-node plan-tree-graph-node--relay"
                  :class="getRelayNodeClass(rowNode, 'relayB')"
                  :data-tooltip="rowNode.node.relayB?.tooltipText"
                  :aria-label="rowNode.node.relayB?.tooltipText"
                  @click.stop="handleRelayClick(rowNode, 'relayB')"
                  @mouseenter="(event) => { showFloatingTooltip(event, rowNode.node.relayB?.tooltipData); handleNodeEnter(rowNode.node.relayB?.hoverTarget) }"
                  @mouseleave="() => { hideFloatingTooltip(); forwardNodeLeave() }"
                >
                  <span class="plan-tree-node-id" :class="getNodeIdClass(rowNode.node.relayB?.lightClass)">{{ rowNode.node.relayB?.displayId }}</span>
                  <span class="plan-tree-node-light" :class="`is-${rowNode.node.relayB?.lightClass}`"></span>
                </span>

                <div
                  v-if="rowNode.node.relayBControlTargets?.length"
                  class="tree-control-side-panel is-relay-control is-right"
                >
                  <span
                    v-for="target in rowNode.node.relayBControlTargets"
                    :key="target.key"
                    class="plan-tree-graph-node plan-tree-graph-node--control"
                    :data-control-target-anchor="getControlTargetAnchorKey(getRelayControlSourceKey(rowNode.planId, 'relayB'), target)"
                    :data-control-source-key="getRelayControlSourceKey(rowNode.planId, 'relayB')"
                    data-control-side="right"
                    :data-tooltip="target.tooltipText"
                    :aria-label="target.tooltipText"
                    @mouseenter="(event) => { showFloatingTooltip(event, target.tooltipData); handleNodeEnter(target.hoverTarget) }"
                    @mouseleave="() => { hideFloatingTooltip(); forwardNodeLeave() }"
                  >
                    <span class="plan-tree-node-light" :class="`is-${target.lightClass}`"></span>
                    <span class="plan-tree-node-id" :class="getNodeIdClass(target.lightClass)">{{ target.displayId }}</span>
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <Teleport to="body">
      <div
        v-if="floatingTooltip.visible"
        class="plan-tree-floating-tooltip"
        :class="{ 'is-structured': floatingTooltip.sections.length > 0 }"
        :style="{
          left: `${floatingTooltip.left}px`,
          top: `${floatingTooltip.top}px`,
        }"
      >
        <template v-if="floatingTooltip.sections.length > 0">
          <div
            v-for="(section, sectionIndex) in floatingTooltip.sections"
            :key="`tooltip-section-${sectionIndex}`"
            class="plan-tree-floating-tooltip__section"
          >
            <div
              v-for="(row, rowIndex) in section.rows"
              :key="`tooltip-row-${sectionIndex}-${rowIndex}`"
              class="plan-tree-floating-tooltip__row"
            >
              <span class="plan-tree-floating-tooltip__label">{{ row.label }}</span>
              <span class="plan-tree-floating-tooltip__value">{{ row.value }}</span>
            </div>
          </div>
        </template>
        <template v-else>
          {{ floatingTooltip.text }}
        </template>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.plan-tree-level-graph {
  --tree-line-color: rgba(148, 163, 184, 0.62);
  --tree-line-width: 1;
  --tree-node-cell-width: 150px;
  --tree-node-control-extra-width: 72px;
  --tree-plan-width: 62px;
  --tree-plan-height: 28px;
  --tree-relay-size: 30px;
  --tree-relay-gap: calc(var(--tree-plan-width) - var(--tree-relay-size));
  --tree-handoff-relay-width: calc(var(--tree-relay-size) * 2 + var(--tree-relay-gap));
  --tree-row-gap: 58px;
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  width: max-content;
  min-width: max-content;
  margin: 0 auto;
  padding: 4px 20px 10px;
  box-sizing: border-box;
}

.plan-tree-link-layer {
  position: absolute;
  left: 0;
  top: 0;
  z-index: 1;
  overflow: visible;
  pointer-events: auto;
  cursor: help;
}

.plan-tree-link-line {
  stroke: var(--tree-line-color);
  stroke-width: var(--tree-line-width);
  vector-effect: non-scaling-stroke;
  shape-rendering: geometricPrecision;
}

.plan-tree-link-line.is-activated {
  stroke: #5cd384;
}

.plan-tree-control-wave-line {
  fill: none;
  stroke: rgba(245, 222, 179, 0.78);
  stroke-width: 1.2;
  vector-effect: non-scaling-stroke;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.plan-tree-controlled-arc-line {
  fill: none;
  stroke: rgba(148, 163, 184, 0.72);
  stroke-width: 1.1;
  vector-effect: non-scaling-stroke;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-dasharray: 2.5 3.5;
}

.plan-tree-controlled-arc-arrow path {
  fill: rgba(148, 163, 184, 0.82);
  stroke: none;
}

.plan-tree-level-rows {
  position: relative;
  z-index: 2;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--tree-row-gap);
  width: max-content;
  min-width: max-content;
}

.plan-tree-level-row {
  display: flex;
  justify-content: center;
  align-items: flex-start;
  gap: 16px;
  width: max-content;
}

.plan-tree-level-node {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  width: var(--tree-node-cell-width);
  flex: 0 0 var(--tree-node-cell-width);
}

.plan-tree-level-node:has(.tree-control-side-panel.is-left) {
  padding-left: var(--tree-node-control-extra-width);
}

.plan-tree-level-node:has(.tree-control-side-panel.is-right) {
  padding-right: var(--tree-node-control-extra-width);
}

.tree-node-payload,
.tree-handoff-relay-block,
.tree-relay-stack,
.tree-control-side-panel {
  position: relative;
  z-index: 2;
}

.tree-node-payload {
  display: flex;
  justify-content: center;
  width: 100%;
}

.plan-tree-node__main-row {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: var(--tree-plan-width);
}

.tree-handoff-relay-block {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: var(--tree-handoff-relay-width);
}

.tree-handoff-internal-fork {
  position: relative;
  width: var(--tree-handoff-relay-width);
  height: 26px;
  flex: 0 0 26px;
}

.tree-handoff-fork-stem,
.tree-handoff-fork-rail,
.tree-handoff-fork-drop {
  position: absolute;
  display: block;
  background-color: var(--tree-line-color);
}

.tree-handoff-fork-stem {
  top: 0;
  left: 50%;
  width: 1px;
  height: 15px;
  transform: translateX(-0.5px);
}

.tree-handoff-fork-rail {
  top: 15px;
  left: calc(var(--tree-relay-size) / 2);
  right: calc(var(--tree-relay-size) / 2);
  height: 1px;
}

.tree-handoff-fork-drop {
  top: 15px;
  width: 1px;
  height: 11px;
}

.tree-handoff-fork-drop.is-left {
  left: calc(var(--tree-relay-size) / 2);
  transform: translateX(-0.5px);
}

.tree-handoff-fork-drop.is-right {
  right: calc(var(--tree-relay-size) / 2);
  transform: translateX(0.5px);
}

.tree-relay-badge {
  position: absolute;
  top: calc(26px + var(--tree-relay-size) / 2);
  left: 50%;
  transform: translate(-50%, -50%);
  z-index: 1;
  color: #22d3ee;
  font-size: 10px;
  font-weight: 700;
  line-height: 1;
  letter-spacing: 0.04em;
  text-shadow:
    -2px 0 var(--bg-header, #1e2329),
    2px 0 var(--bg-header, #1e2329),
    0 -1px var(--bg-header, #1e2329),
    0 1px var(--bg-header, #1e2329);
  background-color: transparent;
  padding: 2px 1px;
  border-radius: 4px;
  pointer-events: auto;
  cursor: help;
}

.tree-relay-badge.is-ono {
  color: #F28B82;
}

:global(.plan-tree-floating-tooltip) {
  position: fixed;
  z-index: var(--z-floating-tooltip, 2147483000);
  transform: translate(-50%, -100%);
  white-space: pre-line;
  color: var(--text-primary);
  background: rgba(15, 23, 42, 0.96);
  border: 1px solid rgba(148, 163, 184, 0.42);
  border-radius: 5px;
  padding: 5px 8px;
  font-size: 11px;
  font-weight: 500;
  line-height: 1.2;
  text-align: left;
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.28);
  pointer-events: none;
}

:global(.plan-tree-floating-tooltip.is-structured) {
  min-width: 160px;
  white-space: normal;
  padding: 7px 9px;
}

:global(.plan-tree-floating-tooltip__section) {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

:global(.plan-tree-floating-tooltip__section + .plan-tree-floating-tooltip__section) {
  margin-top: 7px;
  padding-top: 7px;
  border-top: 1px solid rgba(148, 163, 184, 0.28);
}

:global(.plan-tree-floating-tooltip__row) {
  display: grid;
  grid-template-columns: auto minmax(52px, 1fr);
  align-items: baseline;
  column-gap: 7px;
}

:global(.plan-tree-floating-tooltip__label) {
  color: rgba(226, 232, 240, 0.82);
  text-align: left;
  white-space: nowrap;
}

:global(.plan-tree-floating-tooltip__label::after) {
  content: '：';
}

:global(.plan-tree-floating-tooltip__value) {
  text-align: right;
  white-space: nowrap;
  color: var(--text-primary);
}

:global(.plan-tree-floating-tooltip::after) {
  content: '';
  position: absolute;
  left: 50%;
  top: 100%;
  transform: translateX(-50%);
  border-width: 5px 5px 0;
  border-style: solid;
  border-color: rgba(148, 163, 184, 0.42) transparent transparent;
}

:global([data-theme='light'] .plan-tree-floating-tooltip) {
  color: var(--tooltip-text-primary);
  background: var(--tooltip-bg);
  border-color: var(--tooltip-border);
  box-shadow: var(--tooltip-shadow);
}

:global([data-theme='light'] .plan-tree-floating-tooltip__section + .plan-tree-floating-tooltip__section) {
  border-top-color: var(--tooltip-muted-border);
}

:global([data-theme='light'] .plan-tree-floating-tooltip__label) {
  color: var(--tooltip-text-secondary);
}

:global([data-theme='light'] .plan-tree-floating-tooltip__value) {
  color: var(--tooltip-text-primary);
}

:global([data-theme='light'] .plan-tree-floating-tooltip::after) {
  border-color: var(--tooltip-border) transparent transparent;
}

.tree-relay-row {
  display: flex;
  justify-content: center;
  align-items: flex-start;
  gap: var(--tree-relay-gap);
  width: var(--tree-handoff-relay-width);
}

.tree-relay-stack {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  min-width: var(--tree-relay-size);
  position: relative;
}

.tree-control-side-panel {
  position: absolute;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  top: 50%;
  transform: translateY(-50%);
}

.tree-control-side-panel.is-left {
  right: calc(100% + 16px);
}

.tree-control-side-panel.is-right {
  left: calc(100% + 16px);
}

.tree-control-side-panel.is-relay-control {
  top: calc(var(--tree-relay-size) / 2);
}

.plan-tree-graph-node {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  border: 1px solid rgba(255, 255, 255, 0.2);
  color: var(--text-primary);
  background: rgba(15, 23, 42, 0.9);
  font-size: 11px;
  line-height: 1;
  user-select: none;
  box-sizing: border-box;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}

.plan-tree-graph-node:hover {
  border-color: #22d3ee;
  box-shadow: 0 0 10px rgba(34, 211, 238, 0.42);
  transform: translateY(-1px);
}

.plan-tree-graph-node--plan {
  width: var(--tree-plan-width);
  height: var(--tree-plan-height);
  padding: 0 3px;
  border-radius: 6px;
  cursor: pointer;
}

.plan-tree-graph-node--plan.is-selected {
  border-color: rgba(255, 255, 255, 0.74);
  box-shadow:
    0 0 0 1px rgba(255, 255, 255, 0.16),
    0 0 9px 2px rgba(255, 255, 255, 0.24),
    0 0 14px rgba(34, 211, 238, 0.36);
}

.plan-tree-graph-node--plan.is-highlighted-gold {
  border-color: var(--accent-gold);
  box-shadow:
    0 0 0 1px var(--accent-gold),
    0 0 10px var(--accent-gold);
  animation: plan-tree-node-highlight-gold 1.5s infinite ease-in-out;
}

.plan-tree-graph-node--plan.is-highlighted-cyan {
  border-color: #22d3ee;
  box-shadow:
    0 0 0 1px #22d3ee,
    0 0 10px rgba(34, 211, 238, 0.72);
  animation: plan-tree-node-highlight-cyan 1.5s infinite ease-in-out;
}

.plan-tree-graph-node--relay {
  width: var(--tree-relay-size);
  height: var(--tree-relay-size);
  border-radius: 5px;
}

.plan-tree-graph-node--relay.is-clickable {
  cursor: pointer;
}

.plan-tree-graph-node--relay.is-configurable {
}

.plan-tree-graph-node--relay.is-configurable:hover {
  border-color: var(--accent-green);
  box-shadow:
    0 0 0 1px var(--accent-green),
    0 0 10px rgba(34, 197, 94, 0.45);
}

.plan-tree-graph-node--relay.is-disabled-configure {
  cursor: default;
}

.plan-tree-graph-node--relay.is-highlighted-gold {
  border-color: var(--accent-gold);
  box-shadow:
    0 0 0 1px var(--accent-gold),
    0 0 10px var(--accent-gold);
  animation: plan-tree-node-highlight-gold 1.5s infinite ease-in-out;
}

.plan-tree-graph-node--relay.is-highlighted-cyan {
  border-color: #22d3ee;
  box-shadow:
    0 0 0 1px #22d3ee,
    0 0 10px rgba(34, 211, 238, 0.72);
  animation: plan-tree-node-highlight-cyan 1.5s infinite ease-in-out;
}

.plan-tree-graph-node--control {
  min-width: 36px;
  height: 18px;
  gap: 3px;
  padding: 0 3px;
  border-radius: 8px;
  color: #3f331e;
  background: #f5deb3;
  border-color: rgba(164, 126, 58, 0.72);
  font-size: 8.5px;
  box-shadow: 0 0 7px rgba(245, 222, 179, 0.22);
}

.plan-tree-node-light {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, 0.34);
  background: transparent;
  flex: 0 0 auto;
}

.plan-tree-node-light.is-draft {
  background: #8b95a5;
  border-color: #8b95a5;
  box-shadow:
    0 0 0 1px rgba(139, 149, 165, 0.4),
    0 0 8px rgba(139, 149, 165, 0.72);
  animation: plan-tree-light-breathe-draft 1.7s infinite ease-in-out;
}

.plan-tree-node-light.is-waiting {
  background: #f8fafc;
  border-color: #f8fafc;
  box-shadow:
    0 0 0 1px rgba(248, 250, 252, 0.55),
    0 0 9px rgba(248, 250, 252, 0.85);
  animation: plan-tree-light-breathe-waiting 1.6s infinite ease-in-out;
}

.plan-tree-node-light.is-running {
  background: #22c55e;
  border-color: #22c55e;
  box-shadow:
    0 0 0 1px rgba(34, 197, 94, 0.45),
    0 0 9px rgba(34, 197, 94, 0.82);
  animation: plan-tree-light-breathe-running 1.5s infinite ease-in-out;
}

.plan-tree-node-light.is-completed {
  background: #047857;
  border-color: #047857;
}

.plan-tree-node-light.is-partial {
  background: #8b5cf6;
  border-color: #8b5cf6;
}

.plan-tree-node-light.is-failed {
  background: var(--accent-red);
  border-color: var(--accent-red);
}

.plan-tree-node-light.is-cancelled {
  background: #f97316;
  border-color: #f97316;
}

.plan-tree-node-light.is-off {
  background: transparent;
  box-shadow: none;
}

.plan-tree-node-light.is-other {
  background: #050505;
  border-color: #050505;
}

@keyframes plan-tree-node-highlight-gold {
  0% {
    box-shadow:
      0 0 0 1px var(--accent-gold),
      0 0 6px var(--accent-gold);
  }
  50% {
    box-shadow:
      0 0 0 1px var(--accent-gold),
      0 0 14px var(--accent-gold);
  }
  100% {
    box-shadow:
      0 0 0 1px var(--accent-gold),
      0 0 6px var(--accent-gold);
  }
}

@keyframes plan-tree-node-highlight-cyan {
  0% {
    box-shadow:
      0 0 0 1px #22d3ee,
      0 0 6px rgba(34, 211, 238, 0.64);
  }
  50% {
    box-shadow:
      0 0 0 1px #22d3ee,
      0 0 14px rgba(34, 211, 238, 0.9);
  }
  100% {
    box-shadow:
      0 0 0 1px #22d3ee,
      0 0 6px rgba(34, 211, 238, 0.64);
  }
}

@keyframes plan-tree-light-breathe-draft {
  0%,
  100% {
    box-shadow:
      0 0 0 1px rgba(139, 149, 165, 0.3),
      0 0 6px rgba(139, 149, 165, 0.5);
    transform: scale(1);
  }
  50% {
    box-shadow:
      0 0 0 1px rgba(139, 149, 165, 0.48),
      0 0 12px rgba(139, 149, 165, 0.92);
    transform: scale(1.08);
  }
}

@keyframes plan-tree-light-breathe-waiting {
  0%,
  100% {
    box-shadow:
      0 0 0 1px rgba(248, 250, 252, 0.42),
      0 0 7px rgba(248, 250, 252, 0.62);
    transform: scale(1);
  }
  50% {
    box-shadow:
      0 0 0 1px rgba(248, 250, 252, 0.68),
      0 0 14px rgba(248, 250, 252, 1);
    transform: scale(1.1);
  }
}

@keyframes plan-tree-light-breathe-running {
  0%,
  100% {
    box-shadow:
      0 0 0 1px rgba(34, 197, 94, 0.34),
      0 0 7px rgba(34, 197, 94, 0.58);
    transform: scale(1);
  }
  50% {
    box-shadow:
      0 0 0 1px rgba(34, 197, 94, 0.52),
      0 0 14px rgba(34, 197, 94, 0.95);
    transform: scale(1.1);
  }
}

.plan-tree-node-id {
  max-width: 56px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}

.plan-tree-node-id.is-failed {
  color: var(--accent-red);
  text-decoration: line-through;
  text-decoration-color: var(--accent-red);
  text-decoration-thickness: 1px;
}

.plan-tree-node-id.is-cancelled {
  color: #f97316;
  text-decoration: line-through;
  text-decoration-color: #f97316;
  text-decoration-thickness: 1px;
}

</style>

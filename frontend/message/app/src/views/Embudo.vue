<script setup lang="ts">
import { reactive, ref, computed, onMounted, onBeforeUnmount, nextTick, watch } from 'vue'
import { RouterLink } from 'vue-router'

// ===== Tipos =====
export type AttachmentPreview = {
  id: string
  name: string
  size: number
  type: string
  url?: string
  file?: File
  isImage: boolean
}

export type Stage = { id: string; name: string; color: string }
export type Tag = { id: string; name: string; color: string }
export type Account = { id: string; name: string; phone?: string; color?: string }

export type MessageStatus = 'sending' | 'sent' | 'delivered' | 'seen' | 'failed'
type ReplyOf = { id: string; preview?: string }

export type Message = {
  id: string
  from: 'me' | 'them' | 'system'
  text?: string
  time: string
  forwarded?: boolean
  attachments?: AttachmentPreview[]
  status?: MessageStatus
  error?: string
  replyOf?: ReplyOf
  read?: boolean
}

export type Chat = {
  id: string
  title: string
  subtitle?: string
  avatarColor?: string
  lastTime?: string
  pinned?: boolean
  muted?: boolean
  accountId: string
  messages: Message[]
  unread?: number
}

// ===== Helpers =====
function timeNow () { return new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) }
function getUnreadCount(chat: Chat): number {
  return chat.messages.filter(m => m.from === 'them' && m.read !== true).length
}
function stageName(stageId?: string) {
  if (!stageId) return 'Sin etapa'
  return state.stages.find(s => s.id === stageId)?.name || 'Sin etapa'
}
function stageColor(stageId?: string) {
  if (!stageId) return '#94a3b8'
  return state.stages.find(s => s.id === stageId)?.color || '#94a3b8'
}

// ===== Estado base =====
const state = reactive({
  accounts: [
    { id: 'acc1', name: 'Salchimonster CO (+57)', phone: '+573001234567', color: '#2563eb' },
    { id: 'acc2', name: 'Salchimonster US (+1)',  phone: '+15556311698', color: '#16a34a' },
    { id: 'acc3', name: 'Soporte Técnico',        phone: '',             color: '#f59e0b' },
    { id: 'acc4', name: 'Distrimonster',          phone: '+573115555000', color: '#7c3aed' },
    // { id: 'acc5', name: 'Ingeniería Master',      phone: '+5724480000',   color: '#0ea5e9' },
  ] as Account[],

  tags: [
    { id: 't1',  name: 'Cliente VIP', color: '#f59e0b' },
    { id: 't2',  name: 'Pendiente',   color: '#ef4444' },
    { id: 't3',  name: 'Proveedor',   color: '#22c55e' },
    { id: 't4',  name: 'Soporte',     color: '#3b82f6' },
    { id: 't5',  name: 'Reclamo',     color: '#e11d48' },
    { id: 't6',  name: 'Entrega Hoy', color: '#10b981' },
    { id: 't7',  name: 'Domicilio',   color: '#06b6d4' },
    { id: 't8',  name: 'Prospecto',   color: '#a855f7' },
    { id: 't9',  name: 'Mayorista',   color: '#16a34a' },
    { id: 't10', name: 'Facturación', color: '#f97316' },
  ] as Tag[],

  stages: [
    { id: 's0', name: 'Sin etapa',      color: '#94a3b8' },
    { id: 's1', name: 'Nuevo',          color: '#38bdf8' },
    { id: 's2', name: 'Contactado',     color: '#60a5fa' },
    { id: 's3', name: 'En Proceso',     color: '#34d399' },
    { id: 's4', name: 'Cierre Próximo', color: '#f59e0b' },
    { id: 's5', name: 'Ganado',         color: '#22c55e' },
    { id: 's6', name: 'Perdido',        color: '#ef4444' },
  ] as Stage[],

  chatTags: {
    '1': new Set<string>(['t1']),
    '2': new Set<string>(['t7']),
    '3': new Set<string>(['t2', 't4']),
    '4': new Set<string>(['t8']),
    '5': new Set<string>(['t6']),
    '6': new Set<string>(['t10', 't3']),
    '7': new Set<string>(['t5']),
    '8': new Set<string>(['t3', 't9']),
    '9': new Set<string>(['t4']),
    '10': new Set<string>(['t2', 't7']),
    '11': new Set<string>(['t1', 't6']),
    '12': new Set<string>([]),
  } as Record<string, Set<string>>,

  chatStage: {
    '1': 's2',  '2': 's5',  '3': 's3',  '4': 's1',
    '5': 's3',  '6': 's2',  '7': 's4',  '8': 's2',
    '9': 's3',  '10':'s2', '11':'s4', '12':'s1',
  } as Record<string, string | undefined>,

  chats: [
    {
      id: '1', accountId: 'acc1', title: 'Desarrollos Pro', subtitle: 'Call Center Salchi · Foto',
      avatarColor: '#6a5acd', lastTime: '7:42 p. m.', pinned: false, muted: false, unread: 2,
      messages: [
        { id: 'm1', from: 'system', text: 'Tú: Con eso en mente…', time: '10:55 a. m.' },
        { id: 'm2', from: 'them', text: 'Hace 8 días no se digitó Filadelfia…', time: '2:39 p. m.', read: false },
        { id: 'm3', from: 'me', text: 'Ahora te tengo el dato', time: '2:43 p. m.', status: 'seen' },
        {
          id: 'm3b', from: 'me', text: 'Te paso PDF con evidencia', time: '2:44 p. m.', status: 'delivered', attachments: [
            { id: 'a1', name: 'reporte_filadelfia.pdf', size: 402332, type: 'application/pdf', url: '/assets/samples/reporte.pdf', isImage: false }
          ]
        },
        { id: 'm4', from: 'them', text: 'Buenas tardes', time: '4:33 p. m.', read: false },
        { id: 'm5', from: 'me', text: 'Sigue fallando el link', time: '4:35 p. m.', status: 'delivered' },
        {
          id: 'm6', from: 'them', text: 'Revisa la imagen porfa', time: '4:36 p. m.', read: false, attachments: [
            { id: 'img1', name: 'error_link.png', size: 283334, type: 'image/png', url: '/assets/samples/error_link.png', isImage: true }
          ]
        },
        { id: 'm7', from: 'me', text: 'Ok, veo el 404. Haré un fix.', time: '4:39 p. m.', status: 'sent', replyOf: { id: 'm6', preview: 'Revisa la imagen porfa' } },
      ]
    },
    {
      id: '2', accountId: 'acc1', title: '+1 (555) 631-1698', subtitle: '✓ COMO VA TODO',
      avatarColor: '#21a366', lastTime: '8:22 p. m.', pinned: false, muted: true, unread: 0,
      messages: [
        { id: 'm1', from: 'them', text: '¿Cómo va todo?', time: '8:12 p. m.', read: true },
        { id: 'm2', from: 'me', text: '¡Bien! Hoy cerramos inventario.', time: '8:14 p. m.', status: 'seen' },
        { id: 'm3', from: 'them', text: 'Perfecto, gracias.', time: '8:22 p. m.', read: true },
      ]
    },
    {
      id: '3', accountId: 'acc2', title: 'Proyecto Drones', subtitle: 'Mario: Nah',
      avatarColor: '#e67e22', lastTime: '7:11 p. m.', pinned: true, muted: false, unread: 1,
      messages: [
        {
          id: 'm1', from: 'them', text: 'Adjunté el video de pruebas', time: '6:58 p. m.', read: false, attachments: [
            { id: 'v1', name: 'test_flight.mp4', size: 4203112, type: 'video/mp4', url: '/assets/samples/test_flight.mp4', isImage: false }
          ]
        },
        { id: 'm2', from: 'me', text: 'Recibido, lo reviso y confirmo.', time: '7:11 p. m.', status: 'delivered' },
      ]
    },
    {
      id: '4', accountId: 'acc1', title: 'Laura (Prospecto)', subtitle: 'Interesada en franquicia',
      avatarColor: '#f59e0b', lastTime: '11:05 a. m.', pinned: false, muted: false, unread: 0,
      messages: [
        { id: 'm1', from: 'them', text: 'Hola Andrés, me interesa la franquicia.', time: '10:52 a. m.', read: true },
        {
          id: 'm2', from: 'them', time: '10:53 a. m.', read: true, attachments: [
            { id: 'au1', name: 'nota_voz.ogg', size: 103550, type: 'audio/ogg', url: '/assets/samples/nota_voz.ogg', isImage: false }
          ]
        },
        { id: 'm3', from: 'me', text: '¡Hola Laura! ¿Cuándo podemos agendar una llamada?', time: '11:05 a. m.', status: 'sent' }
      ]
    },
    {
      id: '5', accountId: 'acc1', title: 'Pedidos Palmira', subtitle: 'Entrega b. La Italia',
      avatarColor: '#10b981', lastTime: '6:21 p. m.', pinned: false, muted: false, unread: 3,
      messages: [
        { id: 'm1', from: 'them', text: 'Este es el pedido 1042', time: '6:10 p. m.', read: false },
        {
          id: 'm2', from: 'them', time: '6:11 p. m.', read: false, attachments: [
            { id: 'img2', name: 'pedido_1042.jpg', size: 351994, type: 'image/jpeg', url: '/assets/samples/pedido_1042.jpg', isImage: true }
          ]
        },
        { id: 'm3', from: 'me', text: '¿Confirman dirección y método de pago?', time: '6:15 p. m.', status: 'delivered', replyOf: { id: 'm1', preview: 'Este es el pedido 1042' } },
        { id: 'm4', from: 'them', text: 'Pago en efectivo. Carrera 12 #34-56.', time: '6:18 p. m.', read: false },
        { id: 'm5', from: 'me', text: 'En camino 🚗', time: '6:21 p. m.', status: 'sent' },
      ]
    },
    {
      id: '6', accountId: 'acc4', title: 'Tex Moda (Proveedor)', subtitle: 'Facturas y notas crédito',
      avatarColor: '#334155', lastTime: '4:02 p. m.', pinned: false, muted: true, unread: 0,
      messages: [
        {
          id: 'm1', from: 'them', text: 'Adjunto CSV de precios.', time: '3:58 p. m.', read: true, attachments: [
            { id: 'csv1', name: 'precios_2025_10.csv', size: 120880, type: 'text/csv', url: '/assets/samples/precios.csv', isImage: false }
          ]
        },
        { id: 'm2', from: 'me', text: 'Gracias, lo importo al sistema.', time: '4:02 p. m.', status: 'seen' },
      ]
    },
    {
      id: '7', accountId: 'acc1', title: 'Cliente Reclamo', subtitle: 'Pedido frío',
      avatarColor: '#ef4444', lastTime: '1:40 p. m.', pinned: false, muted: false, unread: 1,
      messages: [
        { id: 'm1', from: 'them', text: 'Llegó frío el pedido 😞', time: '1:28 p. m.', read: false },
        { id: 'm2', from: 'me', text: 'Lamento eso, te enviamos reposición sin costo.', time: '1:31 p. m.', status: 'failed', error: 'Network timeout' },
        { id: 'm3', from: 'me', text: 'Reintento: Vamos a reponerlo hoy mismo 🙏', time: '1:33 p. m.', status: 'delivered' },
        { id: 'm4', from: 'them', text: 'Gracias, quedo pendiente.', time: '1:40 p. m.', read: false },
      ]
    },
    {
      id: '8', accountId: 'acc5', title: 'Blanco y Negro', subtitle: 'Lista de telas disponibles',
      avatarColor: '#1d4ed8', lastTime: '9:15 a. m.', pinned: false, muted: false, unread: 0,
      messages: [
        {
          id: 'm1', from: 'them', text: 'Catálogo y ficha técnica:', time: '9:05 a. m.', read: true, attachments: [
            { id: 'doc1', name: 'catalogo_telas.docx', size: 522002, type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', url: '/assets/samples/catalogo_telas.docx', isImage: false },
            { id: 'pdf2', name: 'ficha_tecnica.pdf', size: 390884, type: 'application/pdf', url: '/assets/samples/ficha_tecnica.pdf', isImage: false },
            { id: 'img3', name: 'muestras.jpg', size: 801221, type: 'image/jpeg', url: '/assets/samples/muestras.jpg', isImage: true }
          ]
        },
        { id: 'm2', from: 'me', text: 'De una, armo pedido mayorista hoy.', time: '9:15 a. m.', status: 'sent' },
      ]
    },
    {
      id: '9', accountId: 'acc3', title: 'Mesa de Ayuda', subtitle: 'Ticket #48211',
      avatarColor: '#0ea5e9', lastTime: '5:04 p. m.', pinned: true, muted: false, unread: 0,
      messages: [
        { id: 'm1', from: 'them', text: 'El POS se congela al imprimir.', time: '4:55 p. m.', read: true },
        { id: 'm2', from: 'me', text: '¿Versión y logs?', time: '4:57 p. m.', status: 'delivered' },
        {
          id: 'm3', from: 'them', text: 'Te reenvío reporte del cajero.', time: '5:02 p. m.', read: true, forwarded: true, attachments: [
            { id: 'log1', name: 'printer_logs.txt', size: 48220, type: 'text/plain', url: '/assets/samples/printer_logs.txt', isImage: false }
          ]
        },
        { id: 'm4', from: 'me', text: 'Veo el buffer colapsado. Subo fix.', time: '5:04 p. m.', status: 'sent', replyOf: { id: 'm3', preview: 'Te reenvío reporte del cajero.' } },
      ]
    },
    {
      id: '10', accountId: 'acc1', title: 'Domicilios Cali', subtitle: 'Ubicaciones y rutas',
      avatarColor: '#0891b2', lastTime: '12:40 p. m.', pinned: false, muted: false, unread: 2,
      messages: [
        {
          id: 'm1', from: 'them', text: 'Mapa: destino Alfonso López', time: '12:32 p. m.', read: false, attachments: [
            { id: 'map1', name: 'mapa_alfonso_lopez.png', size: 233221, type: 'image/png', url: '/assets/samples/mapa.png', isImage: true }
          ]
        },
        { id: 'm2', from: 'me', text: 'Voy asignando motorizado.', time: '12:35 p. m.', status: 'sending' },
        { id: 'm3', from: 'me', text: 'Asignado: Juan P. • ETA 18min', time: '12:40 p. m.', status: 'sent' },
      ]
    },
    {
      id: '11', accountId: 'acc2', title: 'Katherine (VIP)', subtitle: 'Pedido especial',
      avatarColor: '#e11d48', lastTime: '3:05 p. m.', pinned: true, muted: false, unread: 0,
      messages: [
        { id: 'm1', from: 'them', text: '¿Me ayudas con un pedido especial?', time: '2:52 p. m.', read: true },
        { id: 'm2', from: 'me', text: 'Claro, ¿foto de referencia?', time: '2:54 p. m.', status: 'delivered' },
        {
          id: 'm3', from: 'them', time: '2:57 p. m.', read: true, attachments: [
            { id: 'img4', name: 'referencia1.jpg', size: 712009, type: 'image/jpeg', url: '/assets/samples/ref1.jpg', isImage: true },
            { id: 'img5', name: 'referencia2.jpg', size: 680331, type: 'image/jpeg', url: '/assets/samples/ref2.jpg', isImage: true }
          ]
        },
        { id: 'm4', from: 'me', text: 'Perfecto, te paso cotización y tiempos.', time: '3:05 p. m.', status: 'seen' },
      ]
    },
    {
      id: '12', accountId: 'acc2', title: 'Evelyn (NJ)', subtitle: 'English • Delivery Zone',
      avatarColor: '#64748b', lastTime: '10:21 a. m.', pinned: false, muted: false, unread: 1,
      messages: [
        { id: 'm1', from: 'them', text: 'Do you deliver to Newark Ironbound?', time: '10:14 a. m.', read: false },
        { id: 'm2', from: 'me', text: 'Yes! Coverage within 3.5mi. Delivery fee $5.90.', time: '10:18 a. m.', status: 'sent' },
        { id: 'm3', from: 'them', text: 'Great, I’ll order tonight 🙌', time: '10:21 a. m.', read: false },
      ]
    },
  ] as Chat[]
})

// ===== Selección de cuenta a monitorear =====
const selectedAccountId = ref<string>('acc1')

// ===== Kanban por etapas con animación =====
const visibleStages = computed(() => state.stages)
const chatsOfAccount = computed(() => state.chats.filter(c => c.accountId === selectedAccountId.value))

const leadsByStage = computed(() => {
  const map: Record<string, Chat[]> = {}
  for (const st of visibleStages.value) map[st.id] = []
  for (const chat of chatsOfAccount.value) {
    const sid = state.chatStage[chat.id] || 's0'
    if (!map[sid]) map[sid] = []
    map[sid].push(chat)
  }
  for (const k of Object.keys(map)) {
    map[k].sort((a, b) => {
      if (a.pinned && !b.pinned) return -1
      if (!a.pinned && b.pinned) return 1
      return (b.lastTime || '').localeCompare(a.lastTime || '')
    })
  }
  return map
})

// ===== Utilidades (tags por chat) =====
function tagsForChat(chatId: string) {
  return Array.from(state.chatTags[chatId] ?? [])
    .map(tid => state.tags.find(t => t.id === tid))
    .filter(Boolean) as Tag[]
}

// ===== Dirección de movimiento entre columnas =====
// motionDir: chatId -> 'left' | 'right' (se aplica clase dir-*)
const motionDir = reactive<Record<string, 'left' | 'right'>>({})
// guardamos el índice previo de columna para cada chat
const prevStageIdx = reactive<Record<string, number>>({})

function stageIndexOf(stageId?: string): number {
  const id = stageId ?? 's0'
  return visibleStages.value.findIndex(s => s.id === id)
}

// inicializamos índices previos
function initPrevStageIdx() {
  for (const c of state.chats) {
    prevStageIdx[c.id] = stageIndexOf(state.chatStage[c.id] || 's0')
  }
}
onMounted(() => { initPrevStageIdx(); startSim() })
onBeforeUnmount(() => { stopSim() })

// observamos cambios en asignación de etapa
watch(
  () => ({ ...state.chatStage }), // trigger por cambios de propiedades
  (cur) => {
    for (const chatId of Object.keys(cur)) {
      const newIdx = stageIndexOf(cur[chatId])
      const oldIdx = prevStageIdx[chatId]
      if (typeof oldIdx === 'number' && oldIdx !== newIdx) {
        motionDir[chatId] = newIdx > oldIdx ? 'right' : 'left'
        // limpiamos la clase después de la transición
        setTimeout(() => { delete motionDir[chatId] }, 450)
      }
      prevStageIdx[chatId] = newIdx
    }
  }
)

// Si cambias de cuenta, recalculamos base para transiciones fluidas
watch(selectedAccountId, () => {
  nextTick()
  // re-inicializamos los índices previos visibles
  for (const c of chatsOfAccount.value) {
    prevStageIdx[c.id] = stageIndexOf(state.chatStage[c.id] || 's0')
  }
})

// ===== Drag & Drop nativo =====
const draggingChatId = ref<string | null>(null)
const dragOverCol = ref<string | null>(null)

function onDragStart(chatId: string, e: DragEvent) {
  draggingChatId.value = chatId
  e.dataTransfer?.setData('text/plain', chatId)
  if (e.dataTransfer) e.dataTransfer.effectAllowed = 'move'
}
function onDragEnd() {
  draggingChatId.value = null
  dragOverCol.value = null
}
function onDragEnter(colId: string) { dragOverCol.value = colId }
function onDragLeave(colId: string) { if (dragOverCol.value === colId) dragOverCol.value = null }
function allowDrop(e: DragEvent) {
  e.preventDefault()
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
}
function onDrop(colId: string, e: DragEvent) {
  e.preventDefault()
  const chatId = e.dataTransfer?.getData('text/plain') || draggingChatId.value
  if (!chatId) return
  state.chatStage[chatId] = colId
  const chat = state.chats.find(c => c.id === chatId)
  if (chat) chat.lastTime = timeNow()
  draggingChatId.value = null
  dragOverCol.value = null
}

// ===== Simulación: mover 3 chats de etapa cada 3s =====
let simTimer: number | null = null
const isPaused = ref(false)

function randomStageId(exclude?: string) {
  const ids = state.stages.map(s => s.id).filter(id => id !== exclude)
  return ids[Math.floor(Math.random() * ids.length)]
}
function simulateStageMoves() {
  if (isPaused.value) return
  const pool = [...chatsOfAccount.value]
  if (pool.length === 0) return
  const count = Math.min(3, pool.length)
  const picks: Chat[] = []
  while (picks.length < count && pool.length) {
    const idx = Math.floor(Math.random() * pool.length)
    picks.push(pool.splice(idx, 1)[0])
  }
  for (const chat of picks) {
    const cur = state.chatStage[chat.id]
    const next = randomStageId(cur)
    state.chatStage[chat.id] = next
    chat.lastTime = timeNow()
  }
}
function startSim() {
  if (simTimer != null) return
  simTimer = window.setInterval(simulateStageMoves, 3000)
}
function stopSim() {
  if (simTimer) { clearInterval(simTimer); simTimer = null }
}
function togglePause() {
  isPaused.value = !isPaused.value
  if (isPaused.value) stopSim()
  else startSim()
}
</script>

<template>
  <main class="kanban-app">
    <!-- Topbar -->
    <header class="topbar">
      <div class="top-left">
        <div class="logo">
          <img style="height: 32px;" src="https://backend.salchimonster.com/read-photo-product/xai0dVnL" alt="logo" />
        </div>
        <span class="brand">Embudo · WhatsApp Salchimonster</span>
      </div>

      <div class="accounts">
        <div class="acc-select">
          <select v-model="selectedAccountId">
            <option v-for="a in state.accounts" :key="a.id" :value="a.id">{{ a.name }}</option>
          </select>
        </div>

        <!-- Botón Pausa/Reanudar -->
        <button class="pause-btn" @click="togglePause">
          <span v-if="!isPaused">⏸️ Pausar</span>
          <span v-else>▶️ Reanudar</span>
        </button>

        <RouterLink to="/">
          <button class="back-btn">
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <path d="M3 4h18l-7 8v6l-4 2v-8L3 4z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" />
            </svg>
            Volver al chat
          </button>
        </RouterLink>
      </div>
    </header>

    <!-- Kanban -->
    <section class="kanban">
      <div v-for="st in visibleStages" :key="st.id" class="col" :style="{ background: st.color }">
        <div class="col-header" :style="{ background: st.color }">
          <div class="col-title">
            <span class="dot" :style="{ background: st.color }"></span>
            {{ st.name }}
          </div>
          <div class="col-count">
            {{ String(leadsByStage[st.id]?.length || 0).padStart(3, '0') }}
          </div>
        </div>

        <!-- Área destino de drop -->
        <TransitionGroup
          name="lead"
          tag="div"
          class="col-body"
          :class="{ 'col-body--hover': dragOverCol === st.id }"
          @dragover="allowDrop"
          @dragenter="onDragEnter(st.id)"
          @dragleave="onDragLeave(st.id)"
          @drop="onDrop(st.id, $event)"
        >
          <div
            v-for="c in leadsByStage[st.id]"
            :key="c.id"
            class="lead-card"
            :class="motionDir[c.id] ? `dir-${motionDir[c.id]}` : ''"
            draggable="true"
            @dragstart="onDragStart(c.id, $event)"
            @dragend="onDragEnd"
          >
            <div class="lead-grid">
              <div class="avatar" :style="{ backgroundColor: c.avatarColor || '#888' }">
                {{ c.title.slice(0,1).toUpperCase() }}
              </div>

              <div class="lines">
                <div class="l1">
                  <span class="title">{{ c.title }}</span>
                  <span class="time">{{ c.lastTime }}</span>
                </div>
                <div class="l2">
                  <span class="subtitle">{{ c.subtitle }}</span>
                  <span v-if="getUnreadCount(c)" class="badge">{{ getUnreadCount(c) }}</span>
                </div>

                <div class="l3">
                  <div class="tags" v-if="(state.chatTags[c.id]?.size)">
                    <span
                      v-for="t in tagsForChat(c.id)"
                      :key="t.id"
                      class="tag-pill"
                      :style="{ backgroundColor: t.color, borderColor: t.color }"
                    >
                      {{ t.name }}
                    </span>
                  </div>

                  <div class="stage">
                    <span class="stage-pill" :style="{ backgroundColor: stageColor(state.chatStage[c.id]) }">
                      {{ stageName(state.chatStage[c.id]) }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </TransitionGroup>
      </div>
    </section>
  </main>
</template>

<style scoped>
/* ====== Tema claro base ====== */
:root{
  --wa-bg: #f0f2f5;
  --wa-topbar: #ffffff;
  --wa-border: #e1e5ea;
  --wa-text: #111b21;
  --wa-subtle: #667781;
  --wa-accent: #0ea5e9;
}

*{ box-sizing: border-box; }
html, body, .kanban-app { height:100%;min-height: 100.053vh; }
body{ margin:0; background:var(--wa-bg); color:var(--wa-text); font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial; }

.kanban-app{
  display:grid;
  grid-template-rows:56px 1fr;
  height:100vh;
  overflow:hidden;
}

/* Topbar */
.topbar{
  position:sticky; top:0; z-index:10;
  background:var(--wa-topbar);
  border-bottom:1px solid var(--wa-border);
  display:flex; align-items:center; justify-content:space-between;
  padding:0 12px;
}
.top-left{ display:flex; align-items:center; gap:10px; }
.logo{ width:60px; height:26px; display:grid; place-items:center; }
.brand{ font-weight:600; }
.accounts{ display:flex; align-items:center; gap:10px; }
.acc-select{ display:grid; gap:2px; }
.acc-label{ font-size:11px; color:var(--wa-subtle); }
.acc-select select{
  height:32px; border-radius:8px; border:1px solid var(--wa-border);
  background:#fff; color:var(--wa-text); padding:0 8px; min-width:220px;
}

/* Botones topbar */
.pause-btn{
  height:32px; padding:0 10px; border-radius:8px; border:1px solid var(--wa-border);
  background:#fff; cursor:pointer; font-weight:600;
}
.pause-btn:hover{ background:#f9fafb; }
.back-btn{
  background-color: red; border: none; padding: .4rem .5rem;
  font-weight: bold; display: flex; align-items: center; gap: .5rem;
  color: white; border-radius: .3rem; cursor:pointer;
}

/* Kanban layout */
.kanban{
  display:flex;
  gap:12px;
  padding:12px;
  overflow:auto;
}

.col{
  background:#fff;
  border:1px solid var(--wa-border);
  border-radius:.3rem;
  display:grid;
  grid-template-rows:auto 1fr;
  width: 100%;
  min-width: 400px;
}

.col-header{
  display:flex; align-items:center; justify-content:space-between;
  padding:10px 12px;
  color: white;
  position:sticky; top:0; z-index:1;
  background:#fff; /* base (el color real viene del inline style por etapa) */
}
.col-title{ display:flex; align-items:center; gap:8px; font-weight:700; }
.dot{ width:10px; height:10px; border-radius:.3rem; }
.col-count{
  background:#00000023; color:#ffffff; font-weight:bold;
  padding:2px 8px; border-radius:.3rem; font-size: 1.3rem;
  min-width: 3rem; text-align: end;
}

.col-body{
  display:grid;
  gap:8px;
  padding:12px;
  align-content:start;
  background-color: rgba(255, 255, 255, 0.479);
  border: 2px solid transparent;
  border-radius: .4rem;
}
.col-body--hover{
  border-color: #0ea5e9;
  box-shadow: 0 0 0 3px rgba(14,165,233,.15) inset;
}

/* Lead card */
.lead-card{
  border-bottom:1px solid var(--wa-border);
  border-radius:.3rem;
  background:#ffffffa6;
  padding:10px;
  box-shadow: 0 1px 0 rgba(0,0,0,.06);
  cursor: grab;
  transition: all .2s ease;
}
.lead-card:active { cursor: grabbing; }
.lead-card:hover{ background-color: white; }

.lead-grid{
  display:grid;
  grid-template-columns: 40px 1fr;
  gap:10px;
}

.avatar{
  width:32px; height:32px; border-radius:50%;
  display:grid; place-items:center; color:#fff; font-weight:700;
}

.lines{ display:grid; gap:4px; }
.l1{ display:flex; justify-content:space-between; gap:8px; }
.title{ font-weight:600; }
.time{ color:var(--wa-subtle); font-size:12px; }
.l2{
  display:flex; justify-content:space-between; align-items:center; gap:8px;
  color:var(--wa-subtle);
}
.subtitle{
  overflow:hidden; white-space:nowrap; text-overflow:ellipsis; max-width: 260px;
}
.badge{
  min-width:22px; height:20px; padding:0 6px; border-radius:.3rem;
  display:grid; place-items:center; background:var(--wa-accent); color:#fff; font-weight:700; font-size:12px;
}
.l3{ display:flex; justify-content:space-between; gap:6px; align-items:center; flex-wrap:wrap; }
.tags{ display:flex; gap:6px; flex-wrap:wrap; }
.tag-pill{
  display:inline-flex; align-items:center; gap:4px;
  border:1px solid currentColor;
  border-radius:.3rem; color:#fff; font-weight:700; font-size:11px; padding:2px 6px; height:1.5rem;
}
.stage .stage-pill{
  display:inline-flex; align-items:center; gap:4px;
  border:1px solid currentColor; border-radius:.3rem; color:#fff;
  font-weight:700; font-size:11px; padding:2px 6px; height:1.5rem;
}

/* ===== Animaciones “flotando” entre columnas ===== */
.lead-move {
  transition: transform 420ms cubic-bezier(.22,.61,.36,1), opacity 420ms ease;
}
.lead-enter-active,
.lead-leave-active {
  transition: transform 420ms cubic-bezier(.22,.61,.36,1), opacity 420ms ease, filter 420ms ease;
}

/* Estado neutral por si no cambia de columna */
.lead-enter-from:not(.dir-left):not(.dir-left) {
  opacity: 0;
  transform: translateY(-10px) scale(.98);
  filter: blur(2px);
}
.lead-leave-to:not(.dir-left):not(.dir-left) {
  opacity: 0;
  transform: translateY(-12px) scale(.98);
  filter: blur(2px);
}

/* ===== Dirección: DERECHA ===== */
.lead-enter-from.dir-left {
  opacity: 0;
  transform: translate(18px, -10px) scale(.98);
  filter: blur(2px);
}
.lead-leave-to.dir-left {
  opacity: 0;
  transform: translate(18px, -12px) scale(.98);
  filter: blur(2px);
}

/* ===== Dirección: IZQUIERDA ===== */
.lead-enter-from.dir-right {
  opacity: 0;
  transform: translate(-18px, -10px) scale(.98);
  filter: blur(2px);
}
.lead-leave-to.dir-right {
  opacity: 0;
  transform: translate(-18px, -12px) scale(.98);
  filter: blur(2px);
}

/* Scrollbars */
.kanban::-webkit-scrollbar{ height:12px; width:12px; }
.kanban::-webkit-scrollbar-thumb{ background:#d6dadd; border-radius:8px; }
</style>

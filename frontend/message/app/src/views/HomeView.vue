<script setup lang="ts">
import { reactive, ref, computed, onMounted, onBeforeUnmount, nextTick, watch } from 'vue'
import { RouterLink } from 'vue-router'

// ===== Tipos =====
export type AttachmentPreview = {
  id: string
  name: string
  size: number
  type: string
  url?: string        // object URL para preview (imágenes/audio/pdf)
  file?: File
  isImage: boolean
}



const recorder = ref(null)

const clickOutside = (e) => {

  console.log(e)
}

// === Overlays de filtros por barra ===
const watchFiltersLeft = ref<boolean>(false)
const watchFiltersRight = ref<boolean>(false)

// === Nueva: barra de comandos (antes topbar) ===
const cmdOpen = ref(false)
function toggleCmd() { cmdOpen.value = !cmdOpen.value }
function closeCmd() { cmdOpen.value = false }

export type Stage = { id: string; name: string; color: string }

const leftSearch = ref<string>('')     // 🔎 búsqueda sólo para sidebar izquierda
const rightSearch = ref<string>('')     // 🔎 búsqueda sólo para sidebar derecha

// === AHORA acepta también filtro por etapa (wantedStage) ===
function filterChatsBase(
  chats: Chat[],
  searchTxt: string,
  wantedTag: string,
  onlyUnread: boolean,
  wantedStage: string
) {
  const q = searchTxt.trim().toLowerCase()

  return chats.filter(c => {
    const textOk =
      !q ||
      c.title.toLowerCase().includes(q) ||
      (c.subtitle || '').toLowerCase().includes(q)

    const tagOk = wantedTag === 'all' || state.chatTags[c.id]?.has(wantedTag)
    const unreadOk = !onlyUnread || getUnreadCount(c) > 0
    const stageOk = wantedStage === 'all' || state.chatStage[c.id] === wantedStage

    return textOk && tagOk && unreadOk && stageOk
  })
}

const tagFilterLeft = ref<string>('all')
const unreadOnlyLeft = ref<boolean>(false)
const stageFilterLeft = ref<string>('all')

const tagFilterRight = ref<string>('all')
const unreadOnlyRight = ref<boolean>(false)
const stageFilterRight = ref<string>('all')

// Helpers para chips (izquierda)
function setTagLeft(tagId: string | 'all') {
  if (tagId === 'all') { tagFilterLeft.value = 'all'; unreadOnlyLeft.value = false }
  else { tagFilterLeft.value = (tagFilterLeft.value === tagId ? 'all' : tagId) }
}
function toggleUnreadLeft() { unreadOnlyLeft.value = !unreadOnlyLeft.value }
function setStageLeft(stageId: string | 'all') {
  stageFilterLeft.value = stageId === 'all'
    ? 'all'
    : (stageFilterLeft.value === stageId ? 'all' : stageId)
}

// Helpers para chips (derecha)
function setTagRight(tagId: string | 'all') {
  if (tagId === 'all') { tagFilterRight.value = 'all'; unreadOnlyRight.value = false }
  else { tagFilterRight.value = (tagFilterRight.value === tagId ? 'all' : tagId) }
}
function toggleUnreadRight() { unreadOnlyRight.value = !unreadOnlyRight.value }
function setStageRight(stageId: string | 'all') {
  stageFilterRight.value = stageId === 'all'
    ? 'all'
    : (stageFilterRight.value === stageId ? 'all' : stageId)
}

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

export type Tag = { id: string; name: string; color: string }
export type Account = { id: string; name: string; phone?: string; color?: string }

type ReplyRef = { id: string; preview?: string }

// ===== Estado de "responder" y "reenviar" =====
const replyTo = ref<ReplyRef | null>(null)
const forwardMode = ref(false)
const selectedMsgIds = ref<Set<string>>(new Set())
const forwardTargets = ref<Set<string>>(new Set())

function startReply(m: Message) {
  replyTo.value = { id: m.id, preview: (m.text || (m.attachments?.[0]?.name ?? 'Adjunto')) }
  nextTick(() => messageInputRef.value?.focus())
}
function cancelReply() { replyTo.value = null }

function openForwardMode() {
  forwardMode.value = true
  selectedMsgIds.value = new Set()
  forwardTargets.value = new Set()
}
function cancelForwardMode() {
  forwardMode.value = false
  selectedMsgIds.value.clear()
  forwardTargets.value.clear()
}
function toggleSelectForForward(mid: string) {
  if (!forwardMode.value) return
  const s = new Set(selectedMsgIds.value)
  s.has(mid) ? s.delete(mid) : s.add(mid)
  selectedMsgIds.value = s
}
function toggleForwardTarget(chatId: string) {
  const t = new Set(forwardTargets.value)
  t.has(chatId) ? t.delete(chatId) : t.add(chatId)
  forwardTargets.value = t
}
function performForward() {
  const chat = currentChat.value
  if (!chat) return
  if (!selectedMsgIds.value.size || !forwardTargets.value.size) return

  const msgs = chat.messages.filter(m => selectedMsgIds.value.has(m.id))
  const nowTime = timeNow()

  for (const targetId of forwardTargets.value) {
    const target = state.chats.find(c => c.id === targetId)
    if (!target) continue

    for (const src of msgs) {
      const copy: Message = {
        id: crypto.randomUUID(),
        from: 'me',
        text: src.text,
        attachments: src.attachments ? src.attachments.map(a => ({ ...a })) : undefined,
        forwarded: true,
        time: nowTime,
        status: 'sending'
      }
      target.messages.push(copy)
      simulateSend(target, copy, true)
    }
    target.lastTime = nowTime
  }

  systemNote(chat, `⤴ Reenviado a ${forwardTargets.value.size} chat(s)`)
  cancelForwardMode()
}

// ===== Datos de ejemplo =====
const state = reactive({
  accounts: [
    { id: 'acc1', name: 'Salchimonster CO (+57)', phone: '+573001234567', color: '#2563eb' },
    { id: 'acc2', name: 'Salchimonster US (+1)', phone: '+15556311698', color: '#16a34a' },
    { id: 'acc3', name: 'Soporte Técnico', phone: '', color: '#f59e0b' },
    { id: 'acc4', name: 'Distrimonster', phone: '+573115555000', color: '#7c3aed' },
    { id: 'acc5', name: 'Ingeniería Master', phone: '+5724480000', color: '#0ea5e9' },
  ] as Account[],

  search: '',

  // === Catálogo de etiquetas ===
  tags: [
    { id: 't1', name: 'Cliente VIP', color: '#f59e0b' },
    { id: 't2', name: 'Pendiente', color: '#ef4444' },
    { id: 't3', name: 'Proveedor', color: '#22c55e' },
    { id: 't4', name: 'Soporte', color: '#3b82f6' },
    { id: 't5', name: 'Reclamo', color: '#e11d48' },
    { id: 't6', name: 'Entrega Hoy', color: '#10b981' },
    { id: 't7', name: 'Domicilio', color: '#06b6d4' },
    { id: 't8', name: 'Prospecto', color: '#a855f7' },
    { id: 't9', name: 'Mayorista', color: '#16a34a' },
    { id: 't10', name: 'Facturación', color: '#f97316' },
  ] as Tag[],

  // === Catálogo de etapas (Embudo) ===
  stages: [
    { id: 's0', name: 'Sin etapa', color: '#94a3b8' },
    { id: 's1', name: 'Nuevo', color: '#38bdf8' },
    { id: 's2', name: 'Contactado', color: '#60a5fa' },
    { id: 's3', name: 'En Proceso', color: '#34d399' },
    { id: 's4', name: 'Cierre Próximo', color: '#f59e0b' },
    { id: 's5', name: 'Ganado', color: '#22c55e' },
    { id: 's6', name: 'Perdido', color: '#ef4444' },
  ] as Stage[],

  // === Tags por chat ===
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

  // === Etapa por chat (EXCLUSIVA) ===
  chatStage: {
    '1': 's2',
    '2': 's5',
    '3': 's3',
    '4': 's1',
    '5': 's3',
    '6': 's2',
    '7': 's4',
    '8': 's2',
    '9': 's3',
    '10': 's2',
    '11': 's4',
    '12': 's1',
  } as Record<string, string | undefined>,

  // === Chats ===
  chats: [
    {
      id: '1', accountId: 'acc1',
      title: 'Desarrollos Pro', subtitle: 'Call Center Salchi · Foto', avatarColor: '#6a5acd',
      lastTime: '7:42 p. m.', pinned: false, muted: false, unread: 2,
      messages: [
        { id: 'm1', from: 'system', text: 'Tú: Con eso en mente…', time: '10:55 a. m.' },
        { id: 'm2', from: 'them', text: 'Hace 8 días no se digitó Filadelfia…', time: '2:39 p. m.', read: false },
        { id: 'm3', from: 'me', text: 'Ahora te tengo el dato', time: '2:43 p. m.', status: 'seen' },
        {
          id: 'm3b', from: 'me', text: 'Te paso PDF con evidencia', time: '2:44 p. m.', status: 'delivered',
          attachments: [{ id: 'a1', name: 'reporte_filadelfia.pdf', size: 402332, type: 'application/pdf', url: '/assets/samples/reporte.pdf', isImage: false }]
        },
        { id: 'm4', from: 'them', text: 'Buenas tardes', time: '4:33 p. m.', read: false },
        { id: 'm5', from: 'me', text: 'Sigue fallando el link', time: '4:35 p. m.', status: 'delivered' },
        {
          id: 'm6', from: 'them', text: 'Revisa la imagen porfa', time: '4:36 p. m.', read: false,
          attachments: [{ id: 'img1', name: 'error_link.png', size: 283334, type: 'image/png', url: '/assets/samples/error_link.png', isImage: true }]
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
          id: 'm1', from: 'them', text: 'Adjunté el video de pruebas', time: '6:58 p. m.', read: false,
          attachments: [{ id: 'v1', name: 'test_flight.mp4', size: 4203112, type: 'video/mp4', url: '/assets/samples/test_flight.mp4', isImage: false }]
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
          id: 'm2', from: 'them', time: '10:53 a. m.', read: true,
          attachments: [{ id: 'au1', name: 'nota_voz.ogg', size: 103550, type: 'audio/ogg', url: '/assets/samples/nota_voz.ogg', isImage: false }]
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
          id: 'm2', from: 'them', time: '6:11 p. m.', read: false,
          attachments: [{ id: 'img2', name: 'pedido_1042.jpg', size: 351994, type: 'image/jpeg', url: '/assets/samples/pedido_1042.jpg', isImage: true }]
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
          id: 'm1', from: 'them', text: 'Adjunto CSV de precios.', time: '3:58 p. m.', read: true,
          attachments: [{ id: 'csv1', name: 'precios_2025_10.csv', size: 120880, type: 'text/csv', url: '/assets/samples/precios.csv', isImage: false }]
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
          id: 'm1', from: 'them', text: 'Catálogo y ficha técnica:', time: '9:05 a. m.', read: true,
          attachments: [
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
          id: 'm3', from: 'them', text: 'Te reenvío reporte del cajero.', time: '5:02 p. m.', read: true, forwarded: true,
          attachments: [{ id: 'log1', name: 'printer_logs.txt', size: 48220, type: 'text/plain', url: '/assets/samples/printer_logs.txt', isImage: false }]
        },
        { id: 'm4', from: 'me', text: 'Veo el buffer colapsado. Subo fix.', time: '5:04 p. m.', status: 'sent', replyOf: { id: 'm3', preview: 'Te reenvío reporte del cajero.' } },
      ]
    },
    {
      id: '10', accountId: 'acc1', title: 'Domicilios Cali', subtitle: 'Ubicaciones y rutas',
      avatarColor: '#0891b2', lastTime: '12:40 p. m.', pinned: false, muted: false, unread: 2,
      messages: [
        {
          id: 'm1', from: 'them', text: 'Mapa: destino Alfonso López', time: '12:32 p. m.', read: false,
          attachments: [{ id: 'map1', name: 'mapa_alfonso_lopez.png', size: 233221, type: 'image/png', url: '/assets/samples/mapa.png', isImage: true }]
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
          id: 'm3', from: 'them', time: '2:57 p. m.', read: true,
          attachments: [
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

// === selección de cuentas por sidebar ===
const selectedLeftAccountId = ref<string>('acc1')
const selectedRightAccountId = ref<string>('')  // vacío = oculta sidebar derecha

// === grilla dinámica según # barras ===
const columnsStyle = computed(() => {
  const twoColumns = !selectedRightAccountId.value
  return { gridTemplateColumns: twoColumns ? '1fr 2fr' : '1fr 2fr 1fr' }
})

// === chats por cuenta ===
function chatsByAccount(accountId: string) {
  return state.chats.filter(c => c.accountId === accountId)
}

// === seleccionar primer chat válido al cambiar cuentas visibles ===
watch([selectedLeftAccountId, selectedRightAccountId], () => {
  const allShown = new Set<string>()
  if (selectedLeftAccountId.value) for (const c of chatsByAccount(selectedLeftAccountId.value)) allShown.add(c.id)
  if (selectedRightAccountId.value) for (const c of chatsByAccount(selectedRightAccountId.value)) allShown.add(c.id)
  const cur = currentChat.value
  if (!cur || !allShown.has(cur.id)) {
    const candidate = [...allShown][0] || state.chats[0]?.id
    if (candidate) selectChat(candidate)
  }
})

// === Popovers rápidos y filtros globales (no usados ahora) ===
const tagPickerQuickId = ref<string>('')    // etiquetas por item
const stagePickerQuickId = ref<string>('')   // etapas por item

const tagFilter = ref<string>('all')
const unreadOnly = ref<boolean>(false)

// Helpers de tiempo
function timeNow() { return new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) }

const selectedChatId = ref<string>(state.chats[0].id)
const messageDraft = ref('')

// Adjuntos del borrador
const draftFiles = ref<AttachmentPreview[]>([])

// Drag & drop UI
const dragActive = ref(false)
let dragCounter = 0

// Refs
const chatSurfaceRef = ref<HTMLElement | null>(null)
const fileInputRef = ref<HTMLInputElement | null>(null)
const messageInputRef = ref<HTMLInputElement | null>(null)

// ===== Emoji Picker mínimo =====
const showEmoji = ref(false)
const EMOJIS = '😀😁😂🤣😊😍😘😎🤩🤔😴🥳😇😅🙃🤗👍👌🙏💪🔥✨🎯🚀🍕🍔🍟🍩🍰☕🍵🧉📌📎📝💡🧠🛠️🧪🧰📦🧭'.split('')
function toggleEmoji() { showEmoji.value = !showEmoji.value }
function insertEmoji(e: string) {
  const el = messageInputRef.value
  if (!el) { messageDraft.value += e }
  else {
    const start = el.selectionStart || 0
    const end = el.selectionEnd || 0
    const txt = messageDraft.value
    messageDraft.value = txt.slice(0, start) + e + txt.slice(end)
    nextTick(() => {
      const pos = start + e.length
      el.setSelectionRange(pos, pos)
      el.focus()
    })
  }
}

// ===== Grabadora de audio =====
const canRecord = ref<boolean | null>(null)
const isRecording = ref(false)
const recordingMs = ref(0)
let mediaRecorder: MediaRecorder | null = null
let recordTimer: number | null = null
let recordChunks: BlobPart[] = []

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    canRecord.value = true
    recordChunks = []
    mediaRecorder = new MediaRecorder(stream)
    mediaRecorder.ondataavailable = (ev) => ev.data && recordChunks.push(ev.data)
    mediaRecorder.onstop = () => {
      if (!recordChunks.length) return
      const blob = new Blob(recordChunks, { type: mediaRecorder?.mimeType || 'audio/webm' })
      const url = URL.createObjectURL(blob)
      const name = `grabacion-${new Date().toISOString().replaceAll(':', '-')}.${blob.type.includes('mp3') ? 'mp3' : blob.type.includes('ogg') ? 'ogg' : 'webm'}`
      draftFiles.value.push({
        id: crypto.randomUUID(), name, size: blob.size, type: blob.type, url,
        file: new File([blob], name, { type: blob.type }), isImage: false
      })
      stopTimer()
    }
    mediaRecorder.start()
    isRecording.value = true
    recordingMs.value = 0
    startTimer()
  } catch (err) {
    canRecord.value = false
    console.error('Micrófono no disponible:', err)
  }
}
function stopRecording() {
  if (mediaRecorder && isRecording.value) {
    mediaRecorder.stop()
    mediaRecorder.stream.getTracks().forEach(t => t.stop())
    isRecording.value = false
  }
}
function cancelRecording() {
  recordChunks = []
  if (mediaRecorder) {
    try { mediaRecorder.stop() } catch { }
    mediaRecorder.stream.getTracks().forEach(t => t.stop())
  }
  isRecording.value = false
  stopTimer()
}
function startTimer() {
  stopTimer()
  // @ts-ignore
  recordTimer = window.setInterval(() => { recordingMs.value += 100 }, 100)
}
function stopTimer() {
  if (recordTimer) { clearInterval(recordTimer); recordTimer = null }
}
function mmss(ms: number) {
  const s = Math.floor(ms / 1000)
  const mm = String(Math.floor(s / 60)).padStart(2, '0')
  const ss = String(s % 60).padStart(2, '0')
  return `${mm}:${ss}`
}

// ===== Helpers Chats / Lectura =====
function getUnreadCount(chat: Chat): number {
  return chat.messages.filter(m => m.from === 'them' && m.read !== true).length
}
function markChatRead(chat: Chat) {
  let changed = false
  for (const m of chat.messages) {
    if (m.from === 'them' && m.read !== true) { m.read = true; changed = true }
  }
  if (changed) chat.lastTime = chat.lastTime || timeNow()
}
function markChatUnread(chat: Chat) {
  const lastIncoming = [...chat.messages].reverse().find(m => m.from === 'them')
  if (lastIncoming) {
    lastIncoming.read = false
    chat.lastTime = chat.lastTime || timeNow()
  }
}

const chatsSorted = computed<Chat[]>(() => {
  return [...state.chats].sort((a, b) => {
    if (a.pinned && !b.pinned) return -1
    if (!a.pinned && b.pinned) return 1
    return (b.lastTime || '').localeCompare(a.lastTime || '')
  })
})

// === Listas por sidebar aplicando filtros (incluye etapa) ===
const leftChats = computed<Chat[]>(() => {
  const base = chatsSorted.value.filter(c => c.accountId === selectedLeftAccountId.value)
  return filterChatsBase(base, leftSearch.value, tagFilterLeft.value, unreadOnlyLeft.value, stageFilterLeft.value)
})
const rightChats = computed<Chat[]>(() => {
  if (!selectedRightAccountId.value) return []
  const base = chatsSorted.value.filter(c => c.accountId === selectedRightAccountId.value)
  return filterChatsBase(base, rightSearch.value, tagFilterRight.value, unreadOnlyRight.value, stageFilterRight.value)
})

const currentChat = computed<Chat | undefined>(() => state.chats.find(c => c.id === selectedChatId.value))
function selectChat(id: string) {
  selectedChatId.value = id
  nextTick(() => {
    const c = state.chats.find(x => x.id === id)
    if (c) markChatRead(c)
    scrollToBottom()
  })
}

// ===== Archivos =====
function addFilesFromList(list: FileList | File[]) {
  const files = Array.from(list)
  for (const f of files) {
    const isImg = /^image\//.test(f.type)
    const isAudio = /^audio\//.test(f.type)
    const isPdf = f.type === 'application/pdf'
    const url = (isImg || isAudio || isPdf) ? URL.createObjectURL(f) : undefined
    draftFiles.value.push({
      id: crypto.randomUUID(),
      name: f.name, size: f.size, type: f.type, url, file: f, isImage: isImg
    })
  }
}
function openFilePicker() { fileInputRef.value?.click() }
function onFileInputChange(e: Event) {
  const input = e.target as HTMLInputElement
  if (input.files && input.files.length) { addFilesFromList(input.files); input.value = '' }
}
function removeDraftFile(id: string) {
  const idx = draftFiles.value.findIndex(x => x.id === id)
  if (idx >= 0) {
    const item = draftFiles.value[idx]
    if (item.url) URL.revokeObjectURL(item.url)
    draftFiles.value.splice(idx, 1)
  }
}
function clearDraftFiles() {
  for (const item of draftFiles.value) { if (item.url) URL.revokeObjectURL(item.url) }
  draftFiles.value = []
}
function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  const kb = bytes / 1024
  if (kb < 1024) return `${kb.toFixed(1)} KB`
  const mb = kb / 1024
  return `${mb.toFixed(1)} MB`
}

// ===== Simulación de envío / estados =====
let sendCount = 0
const timers: Map<string, number[]> = new Map()
function registerTimer(msgId: string, tid: number) {
  const arr = timers.get(msgId) || []
  arr.push(tid); timers.set(msgId, arr)
}
function clearMsgTimers(msgId: string) {
  const arr = timers.get(msgId); if (!arr) return
  arr.forEach(id => clearTimeout(id)); timers.delete(msgId)
}
function systemNote(chat: Chat, text: string) {
  chat.messages.push({ id: crypto.randomUUID(), from: 'system', text, time: timeNow() })
  nextTick(scrollToBottom)
}
function simulateSend(chat: Chat, msg: Message, forceSuccess = false) {
  const willFail = !forceSuccess && ((++sendCount % 3) === 0)
  const t1 = window.setTimeout(() => {
    if (willFail) {
      msg.status = 'failed'; msg.error = 'No se pudo enviar'
      systemNote(chat, '❌ Mensaje no enviado'); return
    }
    msg.status = 'sent'; msg.time = timeNow()
    const t2 = window.setTimeout(() => {
      msg.status = 'delivered'
      const t3 = window.setTimeout(() => { msg.status = 'seen' }, 1200)
      registerTimer(msg.id, t3)
    }, 900)
    registerTimer(msg.id, t2)
  }, 1200)
  registerTimer(msg.id, t1)
}
function retryMessage(msgId: string) {
  const chat = currentChat.value; if (!chat) return
  const msg = chat.messages.find(m => m.id === msgId && m.from === 'me'); if (!msg) return
  clearMsgTimers(msg.id); msg.status = 'sending'; msg.error = undefined
  systemNote(chat, '↻ Reintentando envío…'); simulateSend(chat, msg, true)
}

// ===== Envío =====
function sendMessage() {
  if (!currentChat.value) return
  const text = messageDraft.value.trim()
  const hasText = Boolean(text)
  const hasFiles = draftFiles.value.length > 0
  if (!hasText && !hasFiles) return

  const msg: Message = {
    id: crypto.randomUUID(),
    from: 'me',
    text: hasText ? text : undefined,
    attachments: hasFiles ? draftFiles.value.map(a => ({ ...a })) : undefined,
    time: timeNow(),
    status: 'sending'
  }
  if (replyTo.value) msg.replyOf = { ...replyTo.value }

  currentChat.value.messages.push(msg)

  messageDraft.value = ''
  clearDraftFiles()
  showEmoji.value = false
  replyTo.value = null
  nextTick(scrollToBottom)

  simulateSend(currentChat.value, msg)
}
function scrollToBottom() {
  const box = document.querySelector('.messages-scroll') as HTMLElement | null
  if (box) box.scrollTop = box.scrollHeight
}

// ===== Drag & drop =====
function onDragEnter(e: DragEvent) { e.preventDefault(); dragCounter++; dragActive.value = true }
function onDragOver(e: DragEvent) { e.preventDefault() }
function onDragLeave(e: DragEvent) { e.preventDefault(); dragCounter--; if (dragCounter <= 0) { dragActive.value = false; dragCounter = 0 } }
function onDrop(e: DragEvent) {
  e.preventDefault(); dragCounter = 0; dragActive.value = false
  if (e.dataTransfer?.files?.length) addFilesFromList(e.dataTransfer.files)
}

// ===== Etiquetas: CRUD y asignación =====
const tagsManagerOpen = ref(false)
const tagEditDraft = reactive<{ id: string | null, name: string, color: string }>({ id: null, name: '', color: '#3b82f6' })
function openTagsManager() { tagEditDraft.id = null; tagEditDraft.name = ''; tagEditDraft.color = '#3b82f6'; tagsManagerOpen.value = true ;cmdOpen.value = false }
function closeTagsManager() { tagsManagerOpen.value = false }
function createOrUpdateTag() {
  const name = tagEditDraft.name.trim()
  const color = tagEditDraft.color || '#3b82f6'
  if (!name) return
  if (tagEditDraft.id) {
    const t = state.tags.find(x => x.id === tagEditDraft.id)
    if (t) { t.name = name; t.color = color }
  } else {
    state.tags.push({ id: crypto.randomUUID(), name, color })
  }
  tagEditDraft.id = null; tagEditDraft.name = ''; tagEditDraft.color = '#3b82f6'
}
function editTag(t: Tag) { tagEditDraft.id = t.id; tagEditDraft.name = t.name; tagEditDraft.color = t.color }
function deleteTag(tagId: string) {
  state.tags = state.tags.filter(t => t.id !== tagId)
  Object.keys(state.chatTags).forEach(cid => state.chatTags[cid]?.delete(tagId))
  if (tagFilterLeft.value === tagId) tagFilterLeft.value = 'all'
  if (tagFilterRight.value === tagId) tagFilterRight.value = 'all'
}
function ensureChatTagSet(chatId: string) { if (!state.chatTags[chatId]) state.chatTags[chatId] = new Set<string>() }
function toggleTagForChat(chatId: string, tagId: string) {
  ensureChatTagSet(chatId)
  const s = state.chatTags[chatId]
  if (s.has(tagId)) s.delete(tagId); else s.add(tagId)
  selectChat(chatId)
}
const tagPickerOpen = ref(false)
function toggleTagPicker() { tagPickerOpen.value = !tagPickerOpen.value }
function assignTagToCurrent(tagId: string) {
  if (!currentChat.value) return
  toggleTagForChat(currentChat.value.id, tagId)
  tagPickerOpen.value = false
}

// ======= EMBUDO: CRUD y asignación (exclusiva) =======
const stagesManagerOpen = ref(false)
const stageEditDraft = reactive<{ id: string | null, name: string, color: string }>({ id: null, name: '', color: '#60a5fa' })

function openStagesManager() { stageEditDraft.id = null; stageEditDraft.name = ''; stageEditDraft.color = '#60a5fa'; stagesManagerOpen.value = true ; cmdOpen.value = false}
function closeStagesManager() { stagesManagerOpen.value = false }

function createOrUpdateStage() {
  const name = stageEditDraft.name.trim()
  const color = stageEditDraft.color || '#60a5fa'
  if (!name) return
  if (stageEditDraft.id) {
    const s = state.stages.find(x => x.id === stageEditDraft.id)
    if (s) { s.name = name; s.color = color }
  } else {
    state.stages.push({ id: crypto.randomUUID(), name, color })
  }
  stageEditDraft.id = null; stageEditDraft.name = ''; stageEditDraft.color = '#60a5fa'
}
function editStage(s: Stage) { stageEditDraft.id = s.id; stageEditDraft.name = s.name; stageEditDraft.color = s.color }
function deleteStage(stageId: string) {
  state.stages = state.stages.filter(s => s.id !== stageId)
  Object.keys(state.chatStage).forEach(cid => { if (state.chatStage[cid] === stageId) state.chatStage[cid] = undefined })
  if (stageFilterLeft.value === stageId) stageFilterLeft.value = 'all'
  if (stageFilterRight.value === stageId) stageFilterRight.value = 'all'
}

// Asignación EXCLUSIVA por chat
function setStageForChat(chatId: string, stageId?: string) {
  state.chatStage[chatId] = stageId
  if (selectedChatId.value === chatId) {
    nextTick(() => { })
  }
}
// Header picker
const stagePickerOpen = ref(false)
function toggleStagePicker() { stagePickerOpen.value = !stagePickerOpen.value }
function assignStageToCurrent(stageId?: string) {
  if (!currentChat.value) return
  setStageForChat(currentChat.value.id, stageId)
  stagePickerOpen.value = false
}
function stageName(stageId?: string) {
  if (!stageId) return 'Sin etapa'
  return state.stages.find(s => s.id === stageId)?.name || 'Sin etapa'
}
function stageColor(stageId?: string) {
  if (!stageId) return '#94a3b8'
  return state.stages.find(s => s.id === stageId)?.color || '#94a3b8'
}

// Marcadores de lectura desde header
function headerMarkRead() { if (currentChat.value) markChatRead(currentChat.value) }
function headerMarkUnread() { if (currentChat.value) markChatUnread(currentChat.value) }

// === Ciclo de vida ===
onMounted(() => {
  const el = chatSurfaceRef.value
  if (el) {
    el.addEventListener('dragenter', onDragEnter)
    el.addEventListener('dragover', onDragOver)
    el.addEventListener('dragleave', onDragLeave)
    el.addEventListener('drop', onDrop)
  }
  nextTick(() => {
    const c = state.chats.find(x => x.id === selectedChatId.value)
    if (c) markChatRead(c)
    scrollToBottom()
  })
})
onBeforeUnmount(() => {
  clearDraftFiles()
  Array.from(timers.keys()).forEach(clearMsgTimers)
  const el = chatSurfaceRef.value
  if (el) {
    el.removeEventListener('dragenter', onDragEnter)
    el.removeEventListener('dragover', onDragOver)
    el.removeEventListener('dragleave', onDragLeave)
    el.removeEventListener('drop', onDrop)
  }
  cancelRecording()
})

function inPath(e: Event, selector: string) {
  const path = (e as any).composedPath?.() || [];
  return path.some((el: any) => el instanceof Element && (el as Element).matches?.(selector));
}

// 👇 cierra todo si el click fue “afuera”
function onGlobalClick(e: MouseEvent) {
  // Popovers rápidos por item (etiquetas / etapas)
  if (!inPath(e, '.tag-popover, .tag-mini, .stage-mini')) {
    tagPickerQuickId.value = '';
    stagePickerQuickId.value = '';
  }

  // Picker de etiquetas del header
  if (!inPath(e, '.tag-picker-wrap')) {
    tagPickerOpen.value = false;
  }

  // Picker de etapas del header
  if (!inPath(e, '.header-stage')) {
    stagePickerOpen.value = false;
  }

  // Panel de emoji
  if (!inPath(e, '.emoji-wrap')) {
    showEmoji.value = false;
  }

  // Gestores / Modales (etiquetas y etapas)
  if (tagsManagerOpen.value && !inPath(e, '.tags-card')) {
    tagsManagerOpen.value = false;
  }
  if (stagesManagerOpen.value && !inPath(e, '.tags-card')) {
    stagesManagerOpen.value = false;
  }

  // Sidebar de comandos
  if (cmdOpen.value && !inPath(e, '.cmd-sidebar, .edge-toggle')) {
    cmdOpen.value = false;
  }

  // Paneles de filtros de las barras (izq/der)
  if (!inPath(e, '.filters, .bar')) {
    watchFiltersLeft.value = false;
    watchFiltersRight.value = false;
  }
}

onMounted(() => {
  // …lo que ya tienes…
  document.addEventListener('click', onGlobalClick, true); // capture para priorizar cierre
});

onBeforeUnmount(() => {
  // …lo que ya tienes…
  document.removeEventListener('click', onGlobalClick, true);
});


</script>

<template>
  <main class="wa-app">
    <!-- ========= Botón flotante de control (abre/cierra sidebar de comandos) ========= -->
    <button class="edge-toggle" :aria-expanded="cmdOpen" aria-controls="cmd-sidebar" title="Abrir panel de comandos"
      @click="toggleCmd">
      ☰
    </button>

    <!-- ========= Sidebar de comandos (antes topbar) ========= -->
    <div class="cmd-backdrop" v-show="cmdOpen" @click="closeCmd" />
    <aside id="cmd-sidebar" class="cmd-sidebar" :class="{ open: cmdOpen }" aria-label="Panel de comandos">
      <div class="cmd-header">
        <div class="logo">
          <img style="height: 32px;" src="https://backend.salchimonster.com/read-photo-product/xai0dVnL" alt="Logo" />
        </div>
        <div class="brand">WhatsApp Salchimonster</div>
        <button class="icon-btn close" @click="closeCmd" title="Cerrar">✕</button>
      </div>

      <div class="cmd-section">
        <div class="cmd-title">Cuentas visibles</div>
        <div class="cmd-grid">
          <label class="cmd-label">Barra izquierda</label>
          <select v-model="selectedLeftAccountId" class="cmd-select">
            <option v-for="a in state.accounts" :key="a.id" :value="a.id">{{ a.name }}</option>
          </select>

          <label class="cmd-label">Barra derecha</label>
          <select v-model="selectedRightAccountId" class="cmd-select">
            <option value="">— Desactivada —</option>
            <option v-for="a in state.accounts" :key="a.id" :value="a.id" :disabled="a.id === selectedLeftAccountId">
              {{ a.name }}
            </option>
          </select>
        </div>
      </div>

      <div class="cmd-section">
        <div class="cmd-title">Gestores</div>
        <div class="cmd-actions">
          <button class="btn primary" @click="openTagsManager">Gestor de etiquetas</button>
          <button class="btn primary" @click="openStagesManager">Gestor de etapas</button>
          <RouterLink to="/embudo" @click.native="closeCmd">
            <button class="btn danger">Ver Embudo</button>
          </RouterLink>
        </div>
      </div>
    </aside>
    <!-- ========= /Sidebar de comandos ========= -->

    <div class="body" :style="columnsStyle"  >
      <!-- ===== Sidebar IZQUIERDA ===== -->
      <aside class="sidebar">
        <div class="search">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <circle cx="11" cy="11" r="7" stroke="currentColor" stroke-width="2" fill="none" />
            <path d="M20 20l-3.5-3.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
          </svg>
          <input v-model="leftSearch" type="text" placeholder="Buscar en esta cuenta" />
        </div>

        <!-- Barra “abrir filtros” IZQUIERDA -->
        <div class="bar" :class="{ 'bar-visible': !watchFiltersLeft }" @mouseenter="() => watchFiltersLeft = true"
          style="position: absolute;height: 2.5rem;background-color:var(--wa-accent);width: 100%;display: flex;color: white; align-items: center;justify-content: center;">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M20 12l-8 8-8-8V4h8l8 8z" fill="none" stroke="currentColor" stroke-width="2"
              stroke-linejoin="round" />
          </svg>
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M3 4h18l-7 8v6l-4 2v-8L3 4z" fill="none" stroke="currentColor" stroke-width="2"
              stroke-linejoin="round" />
          </svg>
          Ver etiquetas y embudo
        </div>

        <!-- Panel de filtros IZQUIERDA -->
        <div class="filters filterLeft" :class="{ 'filtersVisibleLeft': watchFiltersLeft }"
          @mouseleave="() => watchFiltersLeft = false" @mouseenter="() => watchFiltersLeft = true">
          <div class="chip-sep" style="width: 100%;display: flex;">
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <path d="M20 12l-8 8-8-8V4h8l8 8z" fill="none" stroke="currentColor" stroke-width="2"
                stroke-linejoin="round" />
            </svg>
            Etiquetas
          </div>

          <button class="chip" :class="{ 'chip--active': tagFilterLeft === 'all' }"
            @click="setTagLeft('all')">Todos</button>
          <button class="chip" :class="{ 'chip--active': unreadOnlyLeft }" @click="toggleUnreadLeft">No leídos</button>

          <button v-for="t in state.tags" :key="t.id" class="chip chip--tag" :style="{ '--tag-color': t.color }"
            :class="{ 'chip--active': tagFilterLeft === t.id }" @click="setTagLeft(t.id)">
            {{ t.name }}
          </button>

          <div class="chip-sep">
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <path d="M3 4h18l-7 8v6l-4 2v-8L3 4z" fill="none" stroke="currentColor" stroke-width="2"
                stroke-linejoin="round" />
            </svg>
            Etapas del embudo
          </div>

          <button :style="{ '--stage-color': 'black' }" class="chip chip--stage"
            :class="{ 'chip--active': stageFilterLeft === 'all' }" @click="setStageLeft('all')">
            Todas las etapas
          </button>

          <button v-for="s in state.stages" :key="s.id" class="chip chip--stage" :style="{ '--stage-color': s.color }"
            :class="{ 'chip--active': stageFilterLeft === s.id }" @click="setStageLeft(s.id)">
            {{ s.name }}
          </button>
        </div>

        <!-- Lista de chats IZQ -->
        <div class="chat-list">
          <div v-for="c in leftChats" :key="c.id" class="chat-item" :class="{ active: c.id === selectedChatId }"
            @click="selectChat(c.id)">
            <div class="avatar" :style="{ backgroundColor: c.avatarColor || '#888' }">
              {{ c.title.slice(0, 1).toUpperCase() }}
            </div>

            <div class="chat-lines">
              <div class="line1">
                <span class="title">{{ c.title }}</span>
                <span class="time">{{ c.lastTime }}</span>
              </div>
              <div class="line2">
                <span class="subtitle">{{ c.subtitle }}</span>

              </div>

              <div style="display: flex;justify-content: space-between;">
                <div class="line-tags" v-if="state.chatTags[c.id]?.size">
                  <span v-for="tid in Array.from(state.chatTags[c.id])" :key="tid" class="tag-pill"
                    :style="{ borderColor: state.tags.find(t => t.id === tid)?.color, backgroundColor: state.tags.find(t => t.id === tid)?.color }">
                 
                    {{state.tags.find(t => t.id === tid)?.name || 'Etiqueta'}}
                  </span>
                </div>

            
              </div>
            </div>

            <!-- Botones rápidos -->
            <div class="quick-buttons">
              <div style="display: flex;">
 <button class="tag-mini" title="Etiquetar y abrir"
                @click.stop="tagPickerQuickId = (tagPickerQuickId === c.id ? '' : c.id)">🏷️</button>
              <button class="stage-mini" title="Etapa (Embudo)"
                @click.stop="stagePickerQuickId = (stagePickerQuickId === c.id ? '' : c.id)">🪜</button>
              </div>
                             <span v-if="getUnreadCount(c)" class="badge">{{ getUnreadCount(c) }}</span>
                    <div class="line-stage">
                  <span class="stage-pill" :style="{ backgroundColor: stageColor(state.chatStage[c.id]) }">
                   
                    {{ stageName(state.chatStage[c.id]) }}
                  </span>
                </div>
            </div>

            <!-- Popover de etiquetas por item -->
            <div v-if="tagPickerQuickId === c.id" class="tag-popover" @click.stop>
              <div class="tag-pop-title">Etiquetas</div>
              <div class="tag-pop-list">
                <label v-for="t in state.tags" :key="t.id" class="tag-pop-row">
                  <input type="checkbox" :checked="state.chatTags[c.id]?.has(t.id)"
                    @change="toggleTagForChat(c.id, t.id)" />
                  <span class="dot" :style="{ background: t.color }"></span>
                  <span>{{ t.name }}</span>
                </label>
              </div>
            </div>

            <!-- Popover de etapas por item (exclusivo) -->
            <div v-if="stagePickerQuickId === c.id" class="tag-popover" @click.stop>
              <div class="tag-pop-title">Etapa (Embudo)</div>
              <div class="tag-pop-list">
                <label v-for="s in state.stages" :key="s.id" class="tag-pop-row">
                  <input type="radio" :name="`stage-quick-izq-${c.id}`" :checked="state.chatStage[c.id] === s.id"
                    @change="setStageForChat(c.id, s.id)" />
                  <span class="dot" :style="{ background: s.color }"></span>
                  <span>{{ s.name }}</span>
                </label>
                <label class="tag-pop-row">
                  <input type="radio" :name="`stage-quick-izq-${c.id}`" :checked="!state.chatStage[c.id]"
                    @change="setStageForChat(c.id, undefined)" />
                  <span class="dot" :style="{ background: '#94a3b8' }"></span>
                  <span>Sin etapa</span>
                </label>
              </div>
            </div>
          </div>
        </div>
      </aside>

      <!-- ===== Chat (centro) ===== -->
      <section class="chat"   @mouseenter="() => {watchFiltersLeft  = false ; watchFiltersRight = false } " >
        <div class="chat-header" v-if="currentChat">
          <div class="left">
            <div class="avatar" :style="{ backgroundColor: currentChat.avatarColor || '#888' }">
              {{ currentChat.title.slice(0, 1).toUpperCase() }}
            </div>
            <div class="who">
              <div class="title">{{ currentChat.title }}</div>
              <div class="subtitle">en línea · {{ currentChat.subtitle }}</div>
            </div>

            <div class="header-tags" v-if="state.chatTags[currentChat.id]?.size">
              <span v-for="tid in Array.from(state.chatTags[currentChat.id])" :key="tid" class="tag-pill"
                :style="{ borderColor: state.tags.find(t => t.id === tid)?.color, backgroundColor: state.tags.find(t => t.id === tid)?.color }">
                {{state.tags.find(t => t.id === tid)?.name || 'Etiqueta'}}
              </span>
            </div>

            <div class="header-stage">
              <button class="stage-pill stage-pick-btn"
                :style="{ backgroundColor: stageColor(state.chatStage[currentChat.id]) }" @click="toggleStagePicker"
                title="Cambiar etapa">
                {{ stageName(state.chatStage[currentChat.id]) }} ▾
              </button>
              <div v-if="stagePickerOpen" class="tag-popover" @click.stop>
                <div class="tag-pop-title">Etapa (Embudo)</div>
                <div class="tag-pop-list">
                  <label v-for="s in state.stages" :key="s.id" class="tag-pop-row">
                    <input type="radio" name="stage-header" :checked="state.chatStage[currentChat.id] === s.id"
                      @change="assignStageToCurrent(s.id)" />
                    <span class="dot" :style="{ background: s.color }"></span>
                    <span>{{ s.name }}</span>
                  </label>
                  <label class="tag-pop-row">
                    <input type="radio" name="stage-header" :checked="!state.chatStage[currentChat.id]"
                      @change="assignStageToCurrent(undefined)" />
                    <span class="dot" :style="{ background: '#94a3b8' }"></span>
                    <span>Sin etapa</span>
                  </label>
                </div>
              </div>
            </div>
          </div>

          <div class="right">
            <!-- <button class="icon-btn" title="Marcar como leído" @click="headerMarkRead" aria-label="Marcar como leído">
              <svg viewBox="0 0 24 24" width="20" height="20"><path d="M20 6L9 17l-5-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
            </button>
            <button class="icon-btn" title="Marcar como no leído" @click="headerMarkUnread" aria-label="Marcar como no leído">
              <svg viewBox="0 0 24 24" width="20" height="20"><circle cx="12" cy="12" r="6" fill="currentColor" /></svg>
            </button>

            <div class="tag-picker-wrap">
              <button class="icon-btn" title="Etiquetas" @click="toggleTagPicker" aria-haspopup="true" aria-expanded="tagPickerOpen">
                <svg viewBox="0 0 24 24" width="20" height="20"><path d="M20 12l-8 8-8-8V4h8l8 8z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" /></svg>
              </button>
              <div v-if="tagPickerOpen" class="tag-popover" @click.stop>
                <div class="tag-pop-title">Etiquetas</div>
                <div class="tag-pop-list">
                  <label v-for="t in state.tags" :key="t.id" class="tag-pop-row">
                    <input type="checkbox" :checked="state.chatTags[currentChat.id]?.has(t.id)" @change="assignTagToCurrent(t.id)" />
                    <span class="dot" :style="{ background: t.color }"></span>
                    <span>{{ t.name }}</span>
                  </label>
                </div>
              </div>
            </div> -->

            <button class="icon-btn" title="Buscar" aria-label="Buscar">
              <svg viewBox="0 0 24 24" width="20" height="20">
                <circle cx="11" cy="11" r="7" stroke="currentColor" stroke-width="2" fill="none" />
                <path d="M20 20l-3.5-3.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
              </svg>
            </button>
            <!-- <button class="icon-btn" title="Adjuntos" aria-label="Adjuntos" @click="openFilePicker">
              <svg viewBox="0 0 24 24" width="20" height="20">
                <path d="M7 13l5-5a3 3 0 114 4l-7 7a5 5 0 01-7-7l8-8" fill="none" stroke="currentColor" stroke-width="2"
                  stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button> -->
            <!-- <button class="icon-btn" title="Menú" aria-label="Menú">
              <svg viewBox="0 0 24 24" width="20" height="20">
                <circle cx="5" cy="12" r="2" />
                <circle cx="12" cy="12" r="2" />
                <circle cx="19" cy="12" r="2" />
              </svg>
            </button> -->
          </div>
        </div>

        <!-- Superficie de chat + overlay de drop -->
        <div class="chat-surface" ref="chatSurfaceRef">
          <div class="messages-scroll" v-if="currentChat">
            <div v-for="m in currentChat.messages" :key="m.id" class="bubble" :class="{
              me: m.from === 'me',
              them: m.from === 'them',
              system: m.from === 'system',
              selected: forwardMode && selectedMsgIds.has(m.id),
              unread: m.from === 'them' && m.read !== true
            }" @click="forwardMode && toggleSelectForForward(m.id)">

              <label v-if="forwardMode" class="select-forward" @click.stop>
                <input type="checkbox" :checked="selectedMsgIds.has(m.id)" @change="toggleSelectForForward(m.id)" />
                <span>Seleccionar</span>
              </label>


              <template v-if="m.from === 'system'">
                <span class="system-text">{{ m.text }}</span>
              </template>
              <template v-else>
                <div v-if="m.replyOf" class="bubble-quote" :title="`En respuesta a ${m.replyOf.preview || ''}`">
                  <div class="q-bar"></div>
                  <div class="q-body">
                    <div class="q-label">Respondido</div>
                    <div class="q-prev">{{ m.replyOf.preview }}</div>
                  </div>
                </div>

                <div v-if="m.attachments?.length" class="att-grid">
                  <template v-for="att in m.attachments" :key="att.id">
                    <figure v-if="att.isImage" class="att att--img">
                      <img :src="att.url" :alt="att.name" />
                      <figcaption>{{ att.name }}</figcaption>
                    </figure>
                    <div v-else-if="att.type?.startsWith('audio/')" class="att att--audio">
                      <div class="att-meta">
                        <div class="att-name">{{ att.name }}</div>
                        <div class="att-size">{{ formatSize(att.size) }}</div>
                      </div>
                      <audio :src="att.url" controls preload="metadata"></audio>
                    </div>
                    <div v-else-if="att.type === 'application/pdf'" class="att att--pdf">
                      <div class="att-meta">
                        <div class="att-name">{{ att.name }}</div>
                        <div class="att-size">{{ formatSize(att.size) }}</div>
                      </div>
                      <embed :src="att.url" type="application/pdf" class="pdf-embed" />
                    </div>
                    <div v-else class="att att--file">
                      <div class="att-icon" aria-hidden="true">📎</div>
                      <div class="att-meta">
                        <div class="att-name">{{ att.name }}</div>
                        <div class="att-size">{{ formatSize(att.size) }}</div>
                      </div>
                    </div>
                  </template>
                </div>

                <div v-if="!forwardMode" class="msg-actions" :class="{
                  'msg-actions-me': m.from === 'me',
                  'msg-actions-them': m.from === 'them'
                }">

                  <button class="act-btn" @click="startReply(m)" title="Responder">Copiar. ↩</button>
                  <button class="act-btn" @click="startReply(m)" title="Responder">Responder. ↩</button>
                  <button class="act-btn" @click="openForwardMode" title="Reenviar">Reenviar. ⤴</button>

                </div>

                <div v-if="m.text" class="bubble-text">
                  <span v-if="m.forwarded" class="fwd">Reenviado</span>
                  <span>{{ m.text }}</span>
                </div>

                <div class="meta-line">
                  <span v-if="m.from === 'them' && m.read !== true" class="unread-dot" title="Sin leer"></span>
                  <span class="bubble-time">{{ m.time }}</span>
                  <span v-if="m.from === 'me'" class="status-wrap">
                    <span v-if="m.status === 'sending'" class="spinner" aria-label="Enviando" />
                    <span v-else-if="m.status === 'sent'" class="tick">✓</span>
                    <span v-else-if="m.status === 'delivered'" class="ticks">✓✓</span>
                    <span v-else-if="m.status === 'seen'" class="ticks seen">✓✓</span>
                    <span v-else-if="m.status === 'failed'" class="fail">⚠</span>
                  </span>
                </div>

                <div v-if="m.status === 'failed'" class="fail-row">
                  <span class="fail-text">{{ m.error || 'No enviado' }}</span>
                  <button class="retry-btn" @click="retryMessage(m.id)">Reintentar</button>
                </div>
              </template>
            </div>
          </div>

          <div v-show="dragActive" class="drop-overlay" aria-live="polite">
            <div class="drop-card">
              <div class="drop-icon">📥</div>
              <div class="drop-text">Suelta archivos para adjuntarlos</div>
            </div>
          </div>
        </div>

        <!-- Barra de adjuntos -->
        <div v-if="draftFiles.length" class="attachments-preview">
          <div class="preview-title">Vista previa de adjuntos</div>
          <div class="preview-grid">
            <template v-for="file in draftFiles" :key="file.id">
              <figure v-if="/^image\//.test(file.type)" class="pv pv--img">
                <img :src="file.url" :alt="file.name" />
                <figcaption>{{ file.name }} · {{ formatSize(file.size) }}</figcaption>
                <button class="pv-remove" @click="removeDraftFile(file.id)" aria-label="Quitar">×</button>
              </figure>
              <div v-else-if="/^audio\//.test(file.type)" class="pv pv--audio">
                <div class="pv-meta">
                  <div class="pv-name">{{ file.name }}</div>
                  <div class="pv-size">{{ formatSize(file.size) }}</div>
                </div>
                <audio :src="file.url" controls preload="metadata"></audio>
                <button class="pv-remove" @click="removeDraftFile(file.id)" aria-label="Quitar">×</button>
              </div>
              <div v-else-if="file.type === 'application/pdf'" class="pv pv--pdf">
                <div class="pv-meta">
                  <div class="pv-name">{{ file.name }}</div>
                  <div class="pv-size">{{ formatSize(file.size) }}</div>
                </div>
                <embed :src="file.url" type="application/pdf" class="pv-pdf" />
                <button class="pv-remove" @click="removeDraftFile(file.id)" aria-label="Quitar">×</button>
              </div>
              <div class="pv pv--file" v-else>
                <div class="pv-icon">📎</div>
                <div class="pv-meta">
                  <div class="pv-name">{{ file.name }}</div>
                  <div class="pv-size">{{ formatSize(file.size) }}</div>
                </div>
                <button class="pv-remove" @click="removeDraftFile(file.id)" aria-label="Quitar">×</button>
              </div>
            </template>
          </div>
        </div>

        <!-- Composer -->
        <div class="composer">
          <div class="reply-chip" v-if="replyTo" title="Respondiendo a">
            <div class="reply-dot"></div>
            <div class="reply-text">
              <strong>Respondiendo:</strong>
              <span class="reply-prev">{{ replyTo.preview }}</span>
            </div>
            <button class="mini" @click="cancelReply" title="Cancelar">✕</button>
          </div>

          <div class="emoji-wrap">
            <button class="icon-btn" title="Emoji" aria-label="Emoji" @click="toggleEmoji">
              <svg viewBox="0 0 24 24" width="22" height="22">
                <circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="2" fill="none" />
                <path d="M8 14s1.5 2 4 2 4-2 4-2" stroke="currentColor" stroke-width="2" fill="none"
                  stroke-linecap="round" />
                <circle cx="9" cy="10" r="1.2" />
                <circle cx="15" cy="10" r="1.2" />
              </svg>
            </button>
            <div v-show="showEmoji" class="emoji-panel" @mousedown.prevent>
              <button v-for="e in EMOJIS" :key="e" class="emoji-btn" @click="insertEmoji(e)">{{ e }}</button>
            </div>
          </div>

          <button class="icon-btn" title="Adjuntar" aria-label="Adjuntar" @click="openFilePicker">
            <svg viewBox="0 0 24 24" width="22" height="22">
              <path d="M7 13l5-5a3 3 0 114 4l-7 7a5 5 0 01-7-7l8-8" fill="none" stroke="currentColor" stroke-width="2"
                stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>

          <input ref="messageInputRef" v-model="messageDraft" class="composer-input" type="text"
            placeholder="Escribe un mensaje" @keydown.enter.prevent="sendMessage" />

          <div class="recorder">
            <template v-if="isRecording">
              <div class="rec-pill">
                <span class="rec-dot" />
                <span class="rec-txt">Grabando {{ mmss(recordingMs) }}</span>
                <button class="mini danger" @click="cancelRecording" title="Cancelar">✕</button>
                <button class="mini" @click="stopRecording" title="Detener">■</button>
              </div>
            </template>
            <template v-else>
              <button class="icon-btn" title="Grabar audio" aria-label="Grabar audio" @click="startRecording">
                <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
                  <rect x="9" y="2" width="6" height="12" rx="3" />
                  <path d="M12 19v3M7 14a5 5 0 0010 0" fill="none" stroke="currentColor" stroke-width="2" />
                </svg>
              </button>
            </template>
          </div>

          <button class="send-btn" :disabled="!(messageDraft.trim() || draftFiles.length)" @click="sendMessage"
            title="Enviar">
            <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
              <path d="M3 12l18-9-7 9 7 9-18-9z" fill="currentColor" />
            </svg>
          </button>

          <input ref="fileInputRef" type="file" class="hidden-file" multiple accept="image/*,audio/*,application/pdf"
            @change="onFileInputChange" />
        </div>
      </section>

      <!-- ===== Sidebar DERECHA (opcional) ===== -->
      <aside class="sidebar" v-if="selectedRightAccountId">
        <div class="search">
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <circle cx="11" cy="11" r="7" stroke="currentColor" stroke-width="2" fill="none" />
            <path d="M20 20l-3.5-3.5" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
          </svg>
          <input v-model="rightSearch" type="text" placeholder="Buscar en esta cuenta" />
        </div>

        <div class="bar" :class="{ 'bar-visible ': !watchFiltersRight }" @mouseenter="() => watchFiltersRight = true"
          style="position: absolute;height: 2.5rem;background-color:var(--wa-accent);width: 100%;display: flex;color: white; align-items: center;justify-content: center;">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M20 12l-8 8-8-8V4h8l8 8z" fill="none" stroke="currentColor" stroke-width="2"
              stroke-linejoin="round" />
          </svg>
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path d="M3 4h18l-7 8v6l-4 2v-8L3 4z" fill="none" stroke="currentColor" stroke-width="2"
              stroke-linejoin="round" />
          </svg>
          Ver etiquetas y embudo
        </div>

        <div class="filters filterRight" :class="{ 'filtersVisibleRigth': watchFiltersRight }"
          @mouseleave="() => watchFiltersRight = false" @mouseenter="() => watchFiltersRight = true">
          <div class="chip-sep" style="width: 100%;display: flex;">
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <path d="M20 12l-8 8-8-8V4h8l8 8z" fill="none" stroke="currentColor" stroke-width="2"
                stroke-linejoin="round" />
            </svg>
            Etiquetas
          </div>

          <button class="chip" :class="{ 'chip--active': tagFilterRight === 'all' }"
            @click="setTagRight('all')">Todos</button>
          <button class="chip" :class="{ 'chip--active': unreadOnlyRight }" @click="toggleUnreadRight">No
            leídos</button>

          <button v-for="t in state.tags" :key="t.id" class="chip chip--tag" :style="{ '--tag-color': t.color }"
            :class="{ 'chip--active': tagFilterRight === t.id }" @click="setTagRight(t.id)">
            {{ t.name }}
          </button>

          <div class="chip-sep">
            <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
              <path d="M3 4h18l-7 8v6l-4 2v-8L3 4z" fill="none" stroke="currentColor" stroke-width="2"
                stroke-linejoin="round" />
            </svg>
            Etapas del embudo
          </div>

          <button :style="{ '--stage-color': 'black' }" class="chip chip--stage"
            :class="{ 'chip--active': stageFilterRight === 'all' }" @click="setStageRight('all')">Todas las
            etapas</button>

          <button v-for="s in state.stages" :key="s.id" class="chip chip--stage" :style="{ '--stage-color': s.color }"
            :class="{ 'chip--active': stageFilterRight === s.id }" @click="setStageRight(s.id)">
            {{ s.name }}
          </button>
        </div>

        <!-- Lista de chats DERECHA -->
        <div class="chat-list">
          <div v-for="c in rightChats" :key="c.id" class="chat-item" :class="{ active: c.id === selectedChatId }"
            @click="selectChat(c.id)">
            <div class="avatar" :style="{ backgroundColor: c.avatarColor || '#888' }">
              {{ c.title.slice(0, 1).toUpperCase() }}
            </div>

            <div class="chat-lines">
              <div class="line1">
                <span class="title">{{ c.title }}</span>
                <span class="time">{{ c.lastTime }}</span>
              </div>
              <div class="line2">
                <span class="subtitle">{{ c.subtitle }}</span>
                <span v-if="getUnreadCount(c)" class="badge">{{ getUnreadCount(c) }}</span>
              </div>

              <div style="display: flex; gap: 4px;">
                <div class="line-tags" v-if="state.chatTags[c.id]?.size">
                  <span v-for="tid in Array.from(state.chatTags[c.id])" :key="tid" class="tag-pill" :style="{
                    borderColor: state.tags.find(t => t.id === tid)?.color,
                    backgroundColor: state.tags.find(t => t.id === tid)?.color
                  }">
                    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
                      <path d="M20 12l-8 8-8-8V4h8l8 8z" fill="none" stroke="currentColor" stroke-width="2"
                        stroke-linejoin="round" />
                    </svg>
                    {{state.tags.find(t => t.id === tid)?.name || 'Etiqueta'}}
                  </span>
                </div>

                <div class="line-stage">
                  <span class="stage-pill" :style="{ backgroundColor: stageColor(state.chatStage[c.id]) }">
                    <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
                      <path d="M3 4h18l-7 8v6l-4 2v-8L3 4z" fill="none" stroke="currentColor" stroke-width="2"
                        stroke-linejoin="round" />
                    </svg>
                    {{ stageName(state.chatStage[c.id]) }}
                  </span>
                </div>
              </div>
            </div>

            <div class="quick-buttons">
              <button class="tag-mini" title="Etiquetar y abrir"
                @click.stop="tagPickerQuickId = (tagPickerQuickId === c.id ? '' : c.id)">🏷️</button>
              <button class="stage-mini" title="Etapa (Embudo)"
                @click.stop="stagePickerQuickId = (stagePickerQuickId === c.id ? '' : c.id)">🪜</button>
            </div>

            <div v-if="tagPickerQuickId === c.id" class="tag-popover" @click.stop>
              <div class="tag-pop-title">Etiquetas</div>
              <div class="tag-pop-list">
                <label v-for="t in state.tags" :key="t.id" class="tag-pop-row">
                  <input type="checkbox" :checked="state.chatTags[c.id]?.has(t.id)"
                    @change="toggleTagForChat(c.id, t.id)" />
                  <span class="dot" :style="{ background: t.color }"></span>
                  <span>{{ t.name }}</span>
                </label>
              </div>
            </div>

            <div v-if="stagePickerQuickId === c.id" class="tag-popover" @click.stop>
              <div class="tag-pop-title">Etapa (Embudo)</div>
              <div class="tag-pop-list">
                <label v-for="s in state.stages" :key="s.id" class="tag-pop-row">
                  <input type="radio" :name="`stage-quick-der-${c.id}`" :checked="state.chatStage[c.id] === s.id"
                    @change="setStageForChat(c.id, s.id)" />
                  <span class="dot" :style="{ background: s.color }"></span>
                  <span>{{ s.name }}</span>
                </label>
                <label class="tag-pop-row">
                  <input type="radio" :name="`stage-quick-der-${c.id}`" :checked="!state.chatStage[c.id]"
                    @change="setStageForChat(c.id, undefined)" />
                  <span class="dot" :style="{ background: '#94a3b8' }"></span>
                  <span>Sin etapa</span>
                </label>
              </div>
            </div>
          </div>
        </div>
      </aside>
    </div>

    <!-- FAB enviar -->
    <button class="fab-send" v-show="messageDraft.trim() || draftFiles.length" @click="sendMessage"
      aria-label="Enviar mensaje" title="Enviar mensaje">➤</button>

    <!-- Gestor de Etiquetas -->
    <div v-if="tagsManagerOpen" class="tags-modal" role="dialog" aria-modal="true" @click.self="closeTagsManager">
      <div class="tags-card">
        <div class="tags-head">
          <div class="tags-title">Gestor de etiquetas</div>
          <button class="mini" @click="closeTagsManager">✕</button>
        </div>

        <div class="tags-body">
          <div class="tags-form">
            <input class="in" type="text" placeholder="Nombre de etiqueta" v-model="tagEditDraft.name" />
            <input class="in" type="color" v-model="tagEditDraft.color" />
            <button class="btn primary" @click="createOrUpdateTag">{{ tagEditDraft.id ? 'Actualizar' : 'Crear'
              }}</button>
          </div>

          <div class="tags-list">
            <div v-for="t in state.tags" :key="t.id" class="tag-row">
              <span class="dot" :style="{ background: t.color }"></span>
              <span class="tag-name">{{ t.name }}</span>
              <div class="spacer"></div>
              <button class="mini" @click="editTag(t)">Editar</button>
              <button class="mini danger" @click="deleteTag(t.id)">Eliminar</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Gestor de Etapas (Embudo) -->
    <div v-if="stagesManagerOpen" class="tags-modal" role="dialog" aria-modal="true" @click.self="closeStagesManager">
      <div class="tags-card">
        <div class="tags-head">
          <div class="tags-title">Gestor de etapas (Embudo)</div>
          <button class="mini" @click="closeStagesManager">✕</button>
        </div>

        <div class="tags-body">
          <div class="tags-form">
            <input class="in" type="text" placeholder="Nombre de etapa" v-model="stageEditDraft.name" />
            <input class="in" type="color" v-model="stageEditDraft.color" />
            <button class="btn primary" @click="createOrUpdateStage">{{ stageEditDraft.id ? 'Actualizar' : 'Crear'
              }}</button>
          </div>

          <div class="tags-list">
            <div v-for="s in state.stages" :key="s.id" class="tag-row">
              <span class="dot" :style="{ background: s.color }"></span>
              <span class="tag-name">{{ s.name }}</span>
              <div class="spacer"></div>
              <button class="mini" @click="editStage(s)">Editar</button>
              <button class="mini danger" @click="deleteStage(s.id)">Eliminar</button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div class="floating-container" />
  </main>
</template>

<style scoped>
/* ===========================
   Tema claro (WhatsApp-like) — AZUL + EMBUDO
   =========================== */


* {
  box-sizing: border-box;
}

html,
body,
.wa-app {
  height: 100%;
}

.wa-app,
.body,
.sidebar,
.chat,
.cmd-sidebar,
.tags-card,
.tags-body {
  min-height: 0; /* clave para que los hijos con overflow funcionen */
  min-width: 0;
}

body {
  margin: 0;
  background: var(--wa-bg);
  color: var(--wa-text);
  font-family:
    system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans",
    "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", "Twemoji Mozilla",
    "EmojiOne Color", sans-serif;
}

/* ===== Layout general ===== */
.wa-app {
  display: grid;
  grid-template-rows: 1fr;
  /* Sin topbar */
  height: 100vh;
  overflow: hidden;
  position: relative;
}

/* ===== Botón flotante lateral ===== */
.edge-toggle {
  position: fixed;
  left: 0;
  top: 50%;
  transform: translate(-20%, -50%);
  /* sobresale un poco del borde */
  z-index: 120;
  border: none;
  background: var(--wa-accent);
  color: #fff;
  width: 44px;
  height: 64px;
  border-top-right-radius: 12px;
  border-bottom-right-radius: 12px;
  box-shadow: 0 10px 24px rgba(0, 0, 0, .22);
  cursor: pointer;
  font-size: 20px;
  font-weight: 800;
}

/* ===== Sidebar de comandos ===== */
.cmd-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, .35);
  z-index: 109;
}

.cmd-sidebar {
  position: fixed;
  inset: 0 auto 0 0;
  width: var(--cmd-w);
  background: var(--cmd-bg);
  z-index: 110;
  box-shadow: var(--cmd-shadow);
  transform: translateX(-105%);
  transition: transform .28s ease;
  display: grid;
  grid-template-rows: auto 1fr;
}

.cmd-sidebar.open {
  transform: translateX(0);
}

.cmd-header {
  display: grid;
  grid-template-columns: 40px 1fr auto;
  gap: 30px;
  align-items: center;
  padding: 12px;
  border-bottom: 1px solid var(--wa-border);
}

.cmd-header .brand {
  font-weight: 700;
}

.cmd-header .icon-btn.close .icon-btn {
  background: transparent;
  border: none;
  padding: 8px;
  color: #54656f;
  border-radius: .3rem;
  cursor: pointer;
}

.icon-btn {
  background: transparent;
  border: none;
  padding: 8px;
  color: #54656f;
  border-radius: .3rem;
  cursor: pointer;
}

.cmd-section {
  padding: 12px;
  border-bottom: 1px solid var(--wa-border);
}

.cmd-title {
  font-size: 12px;
  color: var(--wa-subtle);
  margin-bottom: 8px;
  text-transform: uppercase;
  letter-spacing: .03em;
  font-weight: 700;
}

.cmd-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 8px;
}

.cmd-label {
  font-size: 12px;
  color: var(--wa-subtle);
}

.cmd-select {
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--wa-border);
  background: #fff;
  color: var(--wa-text);
  padding: 0 10px;
  outline: none;
}

.cmd-actions {
  display: grid;
  grid-auto-flow: row;
  gap: 10px;
}

.btn {
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--wa-border);
  background: #fff;
  color: var(--wa-text);
  padding: 0 12px;
  cursor: pointer;
  font-weight: 700;
}

.btn.primary {
  background: #075985;
  color: #fff;
  border-color: #075985;
}

.btn.danger {
  background: #ef4444;
  color: #fff;
  border-color: #ef4444;
}

/* ===== Body ===== */
.body {
  display: grid;
  grid-template-columns: 1fr 2fr 1fr;
  height: 100%;
  overflow: hidden;
}

/* ===== Sidebar ===== */
.sidebar {
  background: var(--wa-bg-2);
  border-right: 1px solid var(--wa-border);
  display: grid;
  grid-template-rows: auto auto 1fr;
  position: relative;
}

.search {
  display: grid;
  grid-template-columns: 36px 1fr;
  align-items: center;
  gap: 6px;
  padding: 10px 12px;
  padding-top: 3rem;
}

.search input {
  width: 100%;
  height: 36px;
  border-radius: .3rem;
  border: 1px solid var(--wa-border);
  background: #fff;
  color: var(--wa-text);
  padding: 0 10px;
  outline: none;
}

.search input::placeholder {
  color: var(--wa-subtle);
}

/* filtros */
.filters {
  padding: 6px 12px 8px;
  display: flex;
  gap: 4px;
  flex-wrap: wrap;
  position: absolute;
  background-color: white;
  z-index: 10;
  box-shadow: 0 0rem 1rem #00000020;
  transition: all .3s ease;
  width: 100%;
  top: 0;
  opacity: 0;
  padding-bottom: 2rem;
}

.filterLeft {
  right: 100%;

}

.filterRight {
  left: 100%;

}


.filtersVisibleLeft {
  right: 0;
  opacity: 1;
}

.filtersVisibleRigth {
  left: 0;
  opacity: 1;
}

.bar {
  top: -3rem;
  transition: all .4s ease;
}

.bar-visible {
  top: 0rem;
}

.chip {
  background: var(--wa-chip);
  border: 1px solid var(--wa-border);
  color: var(--wa-text);
  padding: .5rem;
  border-radius: .3rem;
  font-size: 12px;
  font-weight: bold;
  cursor: pointer;
  transition: all .2s ease;
}

.chip:hover {
  transform: translateY(-3px);
}

.chip--active {
  background: #4fbeff;
}

.chip--tag {
  background: #fff;
  border-color: var(--tag-color);
  color: var(--tag-color);
}

.chip--tag.chip--active {
  background: var(--tag-color);
  color: #fff;
  border-color: var(--tag-color);
}

.chip--stage {
  background: #fff;
  border-color: var(--stage-color);
  color: var(--stage-color);
}

.chip--stage.chip--active {
  background: var(--stage-color);
  color: #fff;
  border-color: var(--stage-color);
}

.chip-sep {
  width: 100%;
  font-weight: bold;
  display: flex;
  align-items: center;
}

/* tag pills */
.tag-pill {
  display: inline-flex;
  align-items: center;
  gap: 0px;
  border: 1px solid currentColor;
  border-radius: .3rem;
  color: white;
  font-weight: bold;
  font-size: 11px;
  padding: 2px 5px;
  margin-top: 0px;
  /* height: 1.5rem; */
}

/* etapa pill */
.stage-pill {
  display: inline-flex;
  align-items: center;
  gap: 0px;
  border: 1px solid currentColor;
  border-radius: .3rem;
  color: white;
  font-weight: bold;
  font-size: 11px;
  padding: 2px 5px;
  margin-top: 0px;
  min-width: max-content;
  /* height: 1.5rem; */
}

.stage-pick-btn {
  border: none;
  cursor: pointer;
  padding: 2px 5px;
}

/* lista chats */
.chat-list {
  overflow: auto;
  padding: 6px 0;
  background: #fff;
  position: relative;
}

.chat-item {
  width: 100%;
  background: transparent;
  border: none;
  display: grid;
  grid-template-columns: min-content 1fr min-content;
  gap: 2px;
  padding: 10px 12px;
  text-align: left;
  cursor: pointer;
  color: var(--wa-text);
  position: relative;
}

.chat-item:hover {
  background: #f5f6f6;
}

.chat-item.active {
  background: #eef3f6;
}

.avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  color: #fff;
  font-weight: 700;
  user-select: none;
}

.chat-lines {
  display: grid;
  gap: 0px;
}

.line1 {
  display: flex;
  justify-content: space-between;
  gap: 8px;
}

.title {
  font-weight: 600;
}

.time {
  color: var(--wa-subtle);
  font-size: 12px;
}

.line2 {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  color: var(--wa-subtle);
}

.subtitle {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  max-width: 220px;
}

.badge {
  min-width: 22px;
  height: 20px;
  padding: 0 6px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--wa-accent);
  color: white;
  font-weight: 700;
  font-size: 12px;
}

.line-tags {
  display: flex;
  gap: 2px;
  flex-wrap: wrap;
}

/* botones rápidos en item */
.quick-buttons {
  display: flex;
  flex-direction: column;
  grid-auto-flow: column;
  gap: 3px;
  align-content: start;
  justify-content: space-between;
  align-items: end;
}

.tag-mini,
.stage-mini {
  align-self: start;
  border: none;
  background: transparent;
  cursor: pointer;
  font-size: 18px;
  padding: 2px 4px;
  color: #6b7280;
}

.tag-mini:hover,
.stage-mini:hover {
  color: #111b21;
}

/* popover reutilizado */
.tag-popover {
  position: absolute;
  right: 12px;
  top: 48px;
  background: #fff;
  border: 1px solid var(--wa-border);
  border-radius: 12px;
  padding: 8px;
  z-index: 5;
  box-shadow: 0 10px 24px rgba(0, 0, 0, .12);
  min-width: 240px;
}

.tag-pop-title {
  font-size: 12px;
  color: var(--wa-subtle);
  margin-bottom: 6px;
}

.tag-pop-list {
  display: grid;
  gap: 6px;
  max-height: 50vh;
  overflow: auto;
}

.tag-pop-row {
  display: grid;
  grid-template-columns: 16px 12px 1fr;
  align-items: center;
  gap: 8px;
}

.dot {
  width: 10px;
  height: 10px;
  border-radius: .3rem;
}

/* ===== Chat window ===== */
.chat {
  background:
    radial-gradient(transparent 1px, rgba(0, 0, 0, 0.02) 1px) 0 0 / 24px 24px,
    linear-gradient(0deg, #efeae2, #efeae2);
  display: grid;
  grid-template-rows: 60px 1fr auto;
}

.chat-header {
  position: sticky;
  top: 0;
  z-index: 10;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  background: var(--wa-panel);
  border-bottom: 1px solid var(--wa-border);
}

.chat-header .left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.chat-header .who .title {
  font-weight: 600;
}

.chat-header .who .subtitle {
  color: var(--wa-subtle);
  font-size: 12px;
}

.header-tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
  margin-left: 8px;
}

.header-stage {
  position: relative;
}

/* ===== Mensajes ===== */
.chat-surface {
  position: relative;
  overflow: hidden;
}

.messages-scroll {
  position: absolute;
  inset: 0;
  overflow-y: auto;
  padding: 40px 24px 180px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.bubble {
  max-width: min(75%, 720px);
  width: fit-content;
  padding: 8px 10px 6px;
  border-radius: 10px;
  position: relative;
  display: grid;
  gap: 3px;
  line-height: 1.35;
  min-width: 15rem;
  box-shadow: 0 1px 0 rgba(0, 0, 0, 0.08);
  align-self: flex-start;
}

.bubble.them {
  background: var(--wa-bubble-them);
  ;
  border-top-left-radius: 4px;
}

.bubble.me {
  background: var(--wa-bubble-me);
  border-top-right-radius: 4px;
  align-self: flex-end;
}

.bubble.system {
  background: #ffffffb8;
  color: var(--wa-subtle);
  padding: 6px 10px;
  border: 1px dashed var(--wa-border);
  border-radius: .3rem;
  align-self: center;
}

.bubble.unread {
  box-shadow: 0 0 0 2px rgba(14, 165, 233, 0.2);
}

.unread-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: .3rem;
  background: var(--wa-accent);
}

.bubble-quote {
  display: grid;
  grid-template-columns: 4px 1fr;
  gap: 8px;
  background: #f1f5f9;
  border: 1px solid #e2e8f0;
  border-radius: .3rem;
  padding: 6px 8px;
}

.q-bar {
  background: var(--wa-accent);
  border-radius: 2px;
}

.q-body {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.q-label {
  font-size: 11px;
  color: #334155;
  opacity: .8;
}

.q-prev {
  font-size: 12px;
  color: #1f2937;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.bubble-text {
  white-space: pre-wrap;
  word-wrap: break-word;
}

.fwd {
  display: inline-block;
  font-size: 11px;
  color: #2f7760;
  opacity: .9;
  margin-bottom: 2px;
}

.meta-line {
  display: flex;
  gap: 8px;
  justify-content: flex-end;
  align-items: center;
}

.bubble-time {
  font-size: 11px;
  color: #6b7a85;
  opacity: .9;
}

.status-wrap {
  font-size: 11px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.tick {
  opacity: .7;
}

.ticks {
  letter-spacing: -2px;
  opacity: .9;
}

.ticks.seen {
  color: var(--seen);
  opacity: 1;
}

.spinner {
  width: 12px;
  height: 12px;
  border: 2px solid #94a3b8;
  border-top-color: transparent;
  border-radius: 50%;
  display: inline-block;
  animation: spin .9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.fail {
  color: #c02626;
}

.fail-row {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 12px;
  color: #7a2424;
}

.fail-text {
  background: #ffe8ea;
  border: 1px solid #ffd0d5;
  padding: 2px 6px;
  border-radius: .3rem;
}

.retry-btn {
  border: none;
  background: #ffd7db;
  color: #7a2424;
  padding: 4px 8px;
  border-radius: .3rem;
  cursor: pointer;
}

/* Adjuntos */
.att-grid {
  display: grid;
  gap: 8px;
}

.att {
  border-radius: 10px;
  overflow: hidden;
  background: #fff;
  border: 1px solid #00000010;
}

.att--img img {
  display: block;
  max-width: 320px;
  height: auto;
}

.att--img figcaption {
  font-size: 12px;
  padding: 6px 8px;
  color: var(--wa-subtle);
}

.att--file {
  display: grid;
  grid-template-columns: 32px 1fr;
  gap: 8px;
  align-items: center;
  padding: 8px;
}

.att--audio {
  display: grid;
  gap: 6px;
  padding: 8px;
}

.att--pdf {
  display: grid;
  gap: 6px;
  padding: 8px;
}

.att-icon {
  font-size: 18px;
}

.att-meta .att-name {
  font-size: 14px;
}

.att-meta .att-size {
  font-size: 12px;
  color: var(--wa-subtle);
}

.pdf-embed {
  width: 320px;
  height: 240px;
  border: none;
}

/* Overlay drag & drop */
.drop-overlay {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: rgba(0, 0, 0, 0.15);
  z-index: 20;
  pointer-events: none;
}

.drop-card {
  background: #ffffff;
  border: 2px dashed var(--wa-accent);
  color: #0b3b6c;
  padding: 18px 22px;
  border-radius: 14px;
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.12);
  display: grid;
  place-items: center;
  gap: 8px;
}

.drop-icon {
  font-size: 28px;
}

.drop-text {
  font-size: 14px;
}

/* Vista previa adjuntos */
.attachments-preview {
  position: sticky;
  bottom: 64px;
  z-index: 11;
  padding: 10px 12px;
  background: linear-gradient(180deg, rgba(240, 242, 245, 0.96), rgba(240, 242, 245, 0.96));
  border-top: 1px solid var(--wa-border);
  border-bottom: 1px solid var(--wa-border);
}

.preview-title {
  font-size: 12px;
  color: var(--wa-subtle);
  margin: 0 0 8px;
}

.preview-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 10px;
}

.pv {
  position: relative;
  border: 1px solid var(--wa-border);
  border-radius: 10px;
  background: #fff;
  padding: 8px;
}

.pv--img img {
  width: 100%;
  height: auto;
  display: block;
  border-radius: 6px;
}

.pv--audio audio,
.pv--pdf .pv-pdf {
  width: 100%;
}

.pv-pdf {
  height: 200px;
  border: none;
}

.pv-meta {
  display: grid;
  gap: 2px;
  margin-bottom: 6px;
}

.pv-name {
  font-weight: 600;
  font-size: 14px;
}

.pv-size {
  font-size: 12px;
  color: #757575;
}

.pv-icon {
  font-size: 22px;
}

.pv-remove {
  position: absolute;
  top: 0;
  right: 0;
  border: none;
  background: #ff0000;
  color: #ffffff;
  width: 22px;
  height: 22px;
  border-radius: .4rem;
  cursor: pointer;
}

/* Composer */
.composer {
  position: sticky;
  bottom: 0;
  z-index: 10;
  display: grid;
  grid-template-columns: auto auto 1fr auto auto;
  gap: 8px;
  align-items: center;
  padding: 10px;
  background: var(--wa-panel-2);
  border-top: 1px solid var(--wa-border);
}

.composer-input {
  height: 42px;
  border-radius: 10px;
  border: 1px solid var(--wa-border);
  background: #fff;
  color: #111b21;
  padding: 0 12px;
  outline: none;
}

.composer-input::placeholder {
  color: var(--wa-subtle);
}

.send-btn {
  background: var(--wa-accent);
  color: #ffffff;
  border: none;
  height: 42px;
  width: 46px;
  border-radius: 10px;
  cursor: pointer;
  font-weight: 700;
}

.send-btn:disabled {
  opacity: .6;
  cursor: not-allowed;
}

/* Emoji panel */
.emoji-wrap {
  position: relative;
}

.emoji-panel {
  position: absolute;
  bottom: 46px;
  left: 0;
  background: #fff;
  border: 1px solid var(--wa-border);
  border-radius: 12px;
  padding: 6px;
  display: grid;
  grid-template-columns: repeat(10, 1fr);
  gap: 4px;
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.12);
  max-width: 360px;
}

.emoji-btn {
  background: #fff;
  border: none;
  cursor: pointer;
  padding: 6px;
  font-size: 20px;
  line-height: 1;
  border-radius: .3rem;
}

.emoji-btn:hover {
  background: #f3f4f6;
}

/* Grabadora */
.recorder {
  display: grid;
  align-items: center;
}

.rec-pill {
  display: inline-grid;
  grid-auto-flow: column;
  align-items: center;
  gap: 8px;
  background: #ffe8ea;
  color: #a41317;
  border: 1px solid #ffd0d5;
  padding: 6px 10px;
  border-radius: .3rem;
}

.rec-dot {
  width: 8px;
  height: 8px;
  border-radius: .3rem;
  background: #e11;
  display: inline-block;
}

.mini {
  border: none;
  background: #ffffffa0;
  padding: 4px 6px;
  border-radius: .3rem;
  cursor: pointer;
}

.mini.danger {
  background: #ffd7db;
}

/* input file oculto */
.hidden-file {
  position: absolute !important;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  clip-path: inset(50%);
}

/* FAB */
.fab-send {
  position: fixed;
  right: 20px;
  bottom: 20px;
  z-index: 100;
  width: 56px;
  height: 56px;
  border-radius: .3rem;
  border: none;
  cursor: pointer;
  font-size: 22px;
  font-weight: 700;
  background: var(--wa-accent);
  color: #ffffff;
  box-shadow: 0 10px 24px rgba(0, 0, 0, 0.18);
}

.fab-send:active {
  transform: translateY(1px);
}

/* Scrollbars */
.messages-scroll::-webkit-scrollbar,
.chat-list::-webkit-scrollbar {
  width: 10px;
}

.messages-scroll::-webkit-scrollbar-thumb,
.chat-list::-webkit-scrollbar-thumb {
  background: #d6dadd;
  border-radius: .3rem;
}

.messages-scroll::-webkit-scrollbar-track,
.chat-list::-webkit-scrollbar-track {
  background: transparent;
}

/* Acciones por mensaje */
.msg-actions {
  display: flex;
  /* gap: 6px; */
  justify-content: flex-end;
  position: absolute;
  opacity: 0.0;
  border-radius: .3rem .3rem 0 0;
  box-shadow: 0 -.5rem .5rem #00000010;
  right: 0;
  top: -1rem;
  transition: opacity .15s ease;
  margin-top: 2px;
  width: 100%;
  overflow: hidden;
}

.msg-actions-them {
  background-color: var(--wa-bubble-them)
}

.msg-actions-me {
  background-color: var(--wa-bubble-me)
}

.bubble:hover .msg-actions {
  opacity: 1;
}

.act-btn {
  border: none;
  background: #00000000;
  padding: 4px 6px;
  /* border-radius: .3rem; */
  cursor: pointer;
  font-size: 12px;

  min-width: max-content;
  color: #334155;
}

.act-btn:hover {
  background: #00000012;
}

/* Selección de mensajes en modo forward */
.bubble.selected {
  outline: 2px solid var(--wa-accent);
  outline-offset: 1px;
}

.select-forward {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #4b5563;
}

/* Chip "respondiendo a..." */
.reply-chip {
  grid-column: 1 / -1;
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  margin-bottom: 4px;
  border-radius: 10px;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  color: #0b3b6c;
}

.reply-dot {
  width: 8px;
  height: 24px;
  border-radius: 2px;
  background: var(--wa-accent);
}

.reply-text {
  display: grid;
  gap: 2px;
}

.reply-prev {
  display: inline-block;
  max-width: 520px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  color: #1e3a8a;
}

/* Paneles / Modales (reutilizados) */
.tags-modal {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, .35);
  display: grid;
  place-items: center;
  z-index: 100;
}

.tags-card {
  width: min(680px, 95vw);
  background: #fff;
  border: 1px solid var(--wa-border);
  border-radius: 14px;
  box-shadow: 0 20px 40px rgba(0, 0, 0, .18);
  display: grid;
  grid-template-rows: auto 1fr;
  max-height: 80vh;
}

.tags-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid var(--wa-border);
}

.tags-title {
  font-weight: 700;
}

.tags-body {
  display: grid;
  grid-template-rows: auto 1fr;
  gap: 12px;
  padding: 12px 16px;
}

.tags-form {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 8px;
}

.in {
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--wa-border);
  background: #fff;
  color: #111b21;
  padding: 0 10px;
  outline: none;
}

.tags-list {
  overflow: auto;
  display: grid;
  gap: 8px;
}

.tag-row {
  display: grid;
  grid-template-columns: 12px 1fr auto auto;
  gap: 8px;
  align-items: center;
  border: 1px solid var(--wa-border);
  border-radius: 10px;
  padding: 8px 10px;
}

.tag-name {
  font-weight: 600;
}

.spacer {
  flex: 1;
}

.mini.danger {
  background: #ffe5e7;
  color: #7a1b1f;
}

.floating-container {
  position: relative;
  z-index: 10;
}



@media (width < 1024px) {
  *{
  font-size: .7rem !important;
}
}
</style>

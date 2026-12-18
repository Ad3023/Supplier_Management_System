
import axios from 'axios'

const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  timeout: 60000,
  withCredentials: true,
  withXSRFToken: true,
  xsrfCookieName: 'csrftoken',
  xsrfHeaderName: 'X-CSRFToken',
  headers: {
    Accept: 'application/json',
  },
})

export function resolveProductImageUrl(imageUrl) {
  if (typeof imageUrl !== 'string' || !imageUrl.trim()) return ''
  if (imageUrl.startsWith('blob:')) return imageUrl
  try {
    const origin = new URL(apiClient.defaults.baseURL, window.location.origin).origin
    const resolved = new URL(imageUrl, origin)
    return ['http:', 'https:'].includes(resolved.protocol) ? resolved.href : ''
  } catch {
    return ''
  }
}

async function mutateWithCsrf(method, path, payload) {
  const csrfResponse = await apiClient.get('/auth/csrf/')

  const response = await apiClient.request({
    method,
    url: path,
    data: payload,
    headers: {
      'X-CSRFToken': csrfResponse.data.csrfToken,
    },
  })

  return response.data
}

function postWithCsrf(path, payload) {
  return mutateWithCsrf('post', path, payload)
}

export async function getApiHealth({ signal } = {}) {
  const response = await apiClient.get('/health/', { signal })
  return response.data
}

export async function getCurrentUser() {
  const response = await apiClient.get('/auth/me/')
  return response.data.user
}

export function requestEmailVerification(email) {
  return postWithCsrf('/auth/email-verification/request/', { email })
}

export function verifySupplierEmail(payload) {
  return postWithCsrf('/auth/email-verification/confirm/', payload)
}

export function loginSupplier(payload) {
  return postWithCsrf('/auth/login/', payload)
}

export function createSupplierInvitation(email) {
  return postWithCsrf('/auth/invitations/', { email })
}

export function acceptSupplierInvitation(payload) {
  return postWithCsrf('/auth/invitations/accept/', payload)
}

export async function logoutSupplier() {
  return postWithCsrf('/auth/logout/', {})
}

export function requestPasswordReset(email) {
  return postWithCsrf('/auth/password-reset/', email)
}

export function confirmPasswordReset(payload) {
  return postWithCsrf('/auth/password-reset/confirm/', payload)
}

export async function getSupplierUsers(page = 1) {
  const response = await apiClient.get('/auth/users/', { params: { page } })
  return response.data
}

export function updateSupplierUserRole(userId, role) {
  return postWithCsrf(`/auth/users/${userId}/role/`, { role })
}

export async function getSupplierProfile() {
  const response = await apiClient.get('/supplier-profile/')
  return response.data.profile
}

export async function saveSupplierProfile(payload) {
  const result = await mutateWithCsrf('put', '/supplier-profile/', payload)
  return result.profile
}

export async function getProducts(params = {}) {
  const response = await apiClient.get('/products/', { params })
  return response.data
}

export async function getPublicCatalogProducts(params = {}) {
  const response = await apiClient.get('/store/products/', { params })
  return response.data
}

export async function getPublicCatalogProduct(productId) {
  const response = await apiClient.get(`/store/products/${productId}/`)
  return response.data
}

export async function getPublicCatalogCategories(params = {}) {
  const response = await apiClient.get('/store/categories/', { params })
  return response.data
}

export async function getPublicPromotions(params = {}) {
  const response = await apiClient.get('/store/promotions/', { params })
  return response.data
}

export function createProduct(payload) {
  return postWithCsrf('/products/', payload)
}

export async function previewProductImport(file) {
  const payload = new FormData()
  payload.append('file', file)
  return postWithCsrf('/products/import-preview/', payload)
}

export async function validateProductImportRows(rows) {
  const payload = new FormData()
  payload.append('rows', JSON.stringify(rows))
  return postWithCsrf('/products/import-preview/', payload)
}

export async function importProducts(rows) {
  const payload = new FormData()
  const apiRows = rows.map((row, index) => {
    const { imageFile, ...item } = row
    if (imageFile) payload.append(`image_${index}`, imageFile)
    return item
  })
  payload.append('rows', JSON.stringify(apiRows))
  return postWithCsrf('/products/bulk-import/', payload)
}

export async function downloadProductImportTemplate() {
  const response = await apiClient.get('/products/import-template/', {
    responseType: 'blob',
  })
  return response.data
}

export function updateProduct(productId, payload) {
  return mutateWithCsrf('patch', `/products/${productId}/`, payload)
}

export async function getProductColors(productId) {
  const response = await apiClient.get(`/products/${productId}/colors/`)
  return response.data
}

export function createProductColor(productId, payload) {
  return postWithCsrf(`/products/${productId}/colors/`, payload)
}

export function updateProductColor(productId, colorId, payload) {
  return mutateWithCsrf('patch', `/products/${productId}/colors/${colorId}/`, payload)
}

export function deleteProductColor(productId, colorId) {
  return mutateWithCsrf('delete', `/products/${productId}/colors/${colorId}/`)
}

export function deleteProduct(productId) {
  return mutateWithCsrf('delete', `/products/${productId}/`)
}

export async function getCategories(params = {}) {
  const response = await apiClient.get('/categories/', { params })
  return response.data
}

export async function getInventory(params = {}) {
  const response = await apiClient.get('/inventory/', { params })
  return response.data
}

export function updateInventory(productId, payload) {
  return mutateWithCsrf('patch', `/inventory/${productId}/`, payload)
}

export function createCategory(payload) {
  return postWithCsrf('/categories/', payload)
}

export function updateCategory(categoryId, payload) {
  return mutateWithCsrf('patch', `/categories/${categoryId}/`, payload)
}

export function deleteCategory(categoryId) {
  return mutateWithCsrf('delete', `/categories/${categoryId}/`)
}

export async function getBusinessBuyers(params = {}) {
  const response = await apiClient.get('/business-buyers/', { params })
  return response.data
}

export function reviewBusinessBuyer(buyerId, status) {
  return postWithCsrf(`/business-buyers/${buyerId}/review/`, { status })
}

export function rotateBusinessBuyerKey(buyerId) {
  return postWithCsrf(`/business-buyers/${buyerId}/rotate-api-key/`, {})
}

export function deleteBusinessBuyer(buyerId) {
  return mutateWithCsrf('delete', `/business-buyers/${buyerId}/`)
}

export function registerBusinessBuyer(payload) {
  return postWithCsrf('/business-buyers/register/', payload)
}

export function verifyBusinessBuyerEmail(payload) {
  return postWithCsrf('/business-buyers/verify-email/', payload)
}

export function resendBusinessBuyerVerification(email) {
  return postWithCsrf('/business-buyers/resend-verification/', { email })
}

export function activateBusinessBuyerAccount(payload) {
  return postWithCsrf('/buyer-auth/activate/', payload)
}

export function loginBusinessBuyer(payload) {
  return postWithCsrf('/buyer-auth/login/', payload)
}

export async function getBusinessBuyerSession() {
  const response = await apiClient.get('/buyer-auth/me/')
  return response.data.buyer
}

export function generateBuyerApiKey() {
  return postWithCsrf('/buyer-auth/api-key/', {})
}

export function logoutBusinessBuyer() {
  return postWithCsrf('/buyer-auth/logout/', {})
}

export async function getBuyerCart() {
  const response = await apiClient.get('/buyer/cart/')
  return response.data
}

export function addBuyerCartItem(payload) {
  return postWithCsrf('/buyer/cart/', payload)
}

export function updateBuyerCartItem(itemId, payload) {
  return mutateWithCsrf('patch', `/buyer/cart/items/${itemId}/`, payload)
}

export function removeBuyerCartItem(itemId) {
  return mutateWithCsrf('delete', `/buyer/cart/items/${itemId}/`)
}

export async function getBuyerOrders(params = {}) {
  const response = await apiClient.get('/buyer/orders/', { params })
  return response.data
}

export function createBuyerOrder() {
  return postWithCsrf('/buyer/orders/', {})
}

export async function getBuyerOrder(orderNumber) {
  const response = await apiClient.get(`/buyer/orders/${orderNumber}/`)
  return response.data
}

export function cancelBuyerOrder(orderNumber) {
  return postWithCsrf(`/buyer/orders/${orderNumber}/cancel/`, {})
}

export function initializeBuyerOrderPayment(orderNumber) {
  return postWithCsrf(`/buyer/orders/${orderNumber}/payment/initialize/`, {})
}

export function verifyBuyerOrderPayment(orderNumber) {
  return postWithCsrf(`/buyer/orders/${orderNumber}/payment/verify/`, {})
}

export async function getSupplierOrders(params = {}) {
  const response = await apiClient.get('/orders/', { params })
  return response.data
}

export function updateSupplierOrder(orderNumber, payload) {
  return mutateWithCsrf('patch', `/orders/${orderNumber}/`, payload)
}

export function getApiErrorMessage(error) {
  const data = error.response?.data
  if (typeof data?.detail === 'string') return data.detail
  if (data && typeof data === 'object') {
    const messages = Object.entries(data).flatMap(([field, value]) => {
      const entries = Array.isArray(value) ? value : [value]
      return entries.map((message) => `${field}: ${message}`)
    })
    if (messages.length) return messages.join(' ')
  }
  return error.message || 'The request could not be completed.'
}


export async function getAdminNotifications() {
  const response = await apiClient.get('/admin-notifications/')
  return response.data
}

export function markAdminNotificationRead(notificationId) {
  return postWithCsrf(`/admin-notifications/${notificationId}/read/`, {})
}
export async function getReportsAnalytics(params = {}) {
  const response = await apiClient.get('/reports/analytics/', { params })
  return response.data
}

// QR delivery confirmation
export function shipSupplierOrderWithQr(orderNumber) {
  return postWithCsrf(
    `/orders/${encodeURIComponent(orderNumber)}/ship-with-qr/`,
    {}
  )
}

export function generateSupplierOrderDeliveryQr(orderNumber) {
  return postWithCsrf(
    `/orders/${encodeURIComponent(orderNumber)}/delivery-qr/generate/`,
    {}
  )
}

export async function getSupplierOrderDeliveryQr(orderNumber) {
  const response = await apiClient.get(
    `/orders/${encodeURIComponent(orderNumber)}/delivery-qr/`
  )
  return response.data
}

export async function getBuyerDeliveryQr(token) {
  const response = await apiClient.get(
    `/buyer/delivery/${encodeURIComponent(token)}/`
  )
  return response.data
}

export function confirmBuyerDeliveryQr(token) {
  return postWithCsrf(
    `/buyer/delivery/${encodeURIComponent(token)}/confirm/`,
    {}
  )
}


<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div class="card budget-card">
      <div class="budget-row">
        <label for="budget-slider" class="budget-label">{{ t('restocking.budgetSlider') }}</label>
        <strong class="budget-value">{{ formatMoney(budget) }}</strong>
      </div>
      <input
        id="budget-slider"
        class="budget-slider"
        type="range"
        min="0"
        max="100000"
        step="1000"
        v-model.number="budget"
      />
      <div class="budget-scale">
        <span>{{ formatMoney(0) }}</span>
        <span>{{ formatMoney(100000) }}</span>
      </div>
    </div>

    <div v-if="successMessage" class="success-message">{{ successMessage }}</div>
    <div v-if="submitError" class="error">{{ submitError }}</div>

    <div class="stats-grid">
      <div class="stat-card info">
        <div class="stat-label">{{ t('restocking.budget') }}</div>
        <div class="stat-value">{{ formatMoney(budget) }}</div>
      </div>
      <div class="stat-card warning">
        <div class="stat-label">{{ t('restocking.selectedCost') }}</div>
        <div class="stat-value">{{ formatMoney(selectedCost) }}</div>
      </div>
      <div :class="['stat-card', remainingBudget < 0 ? 'danger' : 'success']">
        <div class="stat-label">{{ t('restocking.remaining') }}</div>
        <div class="stat-value">{{ formatMoney(remainingBudget) }}</div>
      </div>
    </div>

    <div v-if="loading" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="error" class="error">{{ error }}</div>
    <div v-else class="card">
      <div class="card-header">
        <h3 class="card-title">{{ t('restocking.recommendations') }} ({{ items.length }})</h3>
        <button
          class="place-order-btn"
          :disabled="selectedItems.length === 0 || submitting"
          @click="placeOrder"
        >
          {{ submitting ? t('restocking.submitting') : t('restocking.placeOrder') }}
        </button>
      </div>

      <div v-if="items.length === 0" class="empty-state">{{ t('restocking.noRecommendations') }}</div>
      <div v-else class="table-container">
        <table>
          <thead>
            <tr>
              <th class="col-check">
                <input
                  type="checkbox"
                  :checked="allSelected"
                  :aria-label="t('restocking.selectAll')"
                  @change="toggleAll($event.target.checked)"
                />
              </th>
              <th>{{ t('restocking.table.sku') }}</th>
              <th>{{ t('restocking.table.name') }}</th>
              <th>{{ t('restocking.table.trend') }}</th>
              <th>{{ t('restocking.table.quantity') }}</th>
              <th>{{ t('restocking.table.unitCost') }}</th>
              <th>{{ t('restocking.table.lineCost') }}</th>
              <th>{{ t('restocking.table.leadTime') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in items" :key="item.sku">
              <td class="col-check">
                <input
                  type="checkbox"
                  :checked="selectedSkus.has(item.sku)"
                  :aria-label="t('restocking.selectItem', { name: item.name })"
                  @change="toggleItem(item.sku, $event.target.checked)"
                />
              </td>
              <td><strong>{{ item.sku }}</strong></td>
              <td>{{ translateProductName(item.name) }}</td>
              <td>
                <span :class="['badge', item.trend]">{{ t(`trends.${item.trend}`) }}</span>
              </td>
              <td>{{ item.quantity.toLocaleString() }}</td>
              <td>{{ formatMoney(item.unit_cost, 2) }}</td>
              <td><strong>{{ formatMoney(item.total_cost) }}</strong></td>
              <td>{{ item.lead_time_days }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrencyWithDecimals } from '../utils/currency'

export default {
  name: 'Restocking',
  setup() {
    const { t, currentLocale, currentCurrency, translateProductName } = useI18n()

    // Budget is always held in USD; only the display is converted
    const budget = ref(20000)
    const loading = ref(true)
    const error = ref(null)
    const items = ref([])
    const selectedSkus = ref(new Set())
    const submitting = ref(false)
    const submitError = ref(null)
    const successMessage = ref(null)

    let debounceTimer = null
    let requestId = 0

    const formatMoney = (amount, decimals = 0) =>
      formatCurrencyWithDecimals(amount, currentCurrency.value, decimals)

    const selectedItems = computed(() => items.value.filter(i => selectedSkus.value.has(i.sku)))
    const selectedCost = computed(() => selectedItems.value.reduce((sum, i) => sum + i.total_cost, 0))
    const remainingBudget = computed(() => budget.value - selectedCost.value)
    const allSelected = computed(() => items.value.length > 0 && selectedItems.value.length === items.value.length)

    const loadRecommendations = async () => {
      const currentRequest = ++requestId
      try {
        loading.value = true
        error.value = null
        const data = await api.getRestockingRecommendations(budget.value)
        if (currentRequest !== requestId) return
        items.value = data.items || []
        selectedSkus.value = new Set(items.value.map(i => i.sku))
      } catch (err) {
        if (currentRequest !== requestId) return
        error.value = t('restocking.loadFailed') + ': ' + err.message
        items.value = []
        selectedSkus.value = new Set()
      } finally {
        if (currentRequest === requestId) loading.value = false
      }
    }

    // Debounce fetches while the slider is being dragged
    watch(budget, () => {
      successMessage.value = null
      clearTimeout(debounceTimer)
      debounceTimer = setTimeout(loadRecommendations, 300)
    })

    const toggleItem = (sku, checked) => {
      const next = new Set(selectedSkus.value)
      if (checked) next.add(sku)
      else next.delete(sku)
      selectedSkus.value = next
    }

    const toggleAll = (checked) => {
      selectedSkus.value = checked ? new Set(items.value.map(i => i.sku)) : new Set()
    }

    const formatDate = (dateString) => {
      const date = new Date(dateString)
      if (isNaN(date.getTime())) return dateString
      const locale = currentLocale.value === 'ja' ? 'ja-JP' : 'en-US'
      return date.toLocaleDateString(locale, { year: 'numeric', month: 'short', day: 'numeric' })
    }

    const placeOrder = async () => {
      if (selectedItems.value.length === 0 || submitting.value) return
      // Make sure a pending debounced fetch does not replace the list mid-submit
      clearTimeout(debounceTimer)
      try {
        submitting.value = true
        submitError.value = null
        successMessage.value = null
        const order = await api.createRestockingOrder({
          items: selectedItems.value.map(i => ({
            sku: i.sku,
            name: i.name,
            quantity: i.quantity,
            unit_cost: i.unit_cost,
            lead_time_days: i.lead_time_days
          })),
          budget: budget.value
        })
        successMessage.value = t('restocking.orderSuccess', {
          orderNumber: order.order_number,
          date: formatDate(order.expected_delivery)
        })
        await loadRecommendations()
      } catch (err) {
        const detail = err.response && err.response.data && err.response.data.detail
        submitError.value = t('restocking.orderFailed') + ': ' + (typeof detail === 'string' ? detail : err.message)
      } finally {
        submitting.value = false
      }
    }

    onMounted(loadRecommendations)
    onBeforeUnmount(() => clearTimeout(debounceTimer))

    return {
      t,
      budget,
      loading,
      error,
      items,
      selectedSkus,
      selectedItems,
      selectedCost,
      remainingBudget,
      allSelected,
      submitting,
      submitError,
      successMessage,
      formatMoney,
      toggleItem,
      toggleAll,
      placeOrder,
      translateProductName
    }
  }
}
</script>

<style scoped>
.budget-card {
  padding: 1.5rem;
  margin-bottom: 1.5rem;
}

.budget-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 0.75rem;
}

.budget-label {
  font-size: 0.875rem;
  font-weight: 600;
  color: #64748b;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.budget-value {
  font-size: 1.5rem;
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  accent-color: #3b82f6;
}

.budget-scale {
  display: flex;
  justify-content: space-between;
  font-size: 0.813rem;
  color: #64748b;
}

.success-message {
  background: #d1fae5;
  border: 1px solid #10b981;
  color: #065f46;
  border-radius: 8px;
  padding: 0.75rem 1rem;
  margin-bottom: 1.5rem;
}

.place-order-btn {
  background: #3b82f6;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.5rem 1.25rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}

.place-order-btn:hover:not(:disabled) {
  background: #2563eb;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.col-check {
  width: 40px;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
}
</style>

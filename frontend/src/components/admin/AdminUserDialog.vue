<script setup lang="ts">
import { Ban, ShieldCheck, X } from "@lucide/vue";
import { onMounted, ref, watch } from "vue";
import type { UserDetails } from "../../api/admin-contracts";
import {
  labelKey,
  labelTime,
  latency,
  number,
  signalLabels,
  statusLabels,
  tokens,
} from "../../features/admin/format";
import AdminChart from "./AdminChart.vue";
import AdminRank from "./AdminRank.vue";

const props = defineProps<{
  id: string;
  selfId?: string;
  data?: UserDetails;
  busy: boolean;
  error: string;
  moderationBusy: boolean;
  moderationError: string;
}>();
const emit = defineEmits<{
  close: [];
  retry: [];
  moderate: [action: "ban" | "unban", reason: string];
}>();
const dialog = ref<HTMLDialogElement>();
const action = ref<"ban" | "unban">();
const reason = ref("");
onMounted(() => dialog.value?.showModal());
watch(
  () => props.data?.user.status,
  (status, prior) => {
    if (prior && status !== prior) {
      action.value = undefined;
      reason.value = "";
    }
  },
);
function close() {
  if (!props.moderationBusy) dialog.value?.close();
}
</script>

<template>
  <dialog
    ref="dialog"
    class="admin-dialog"
    aria-labelledby="admin-user-title"
    @close="emit('close')"
    @cancel.prevent="close"
    @click.self="close"
  >
    <div class="admin-dialog-content">
      <header class="admin-dialog-top">
        <div>
          <h2 id="admin-user-title">
            {{ data?.user.display_name || "Пользователь" }}
          </h2>
          <code>{{ id }}</code>
        </div>
        <button
          type="button"
          aria-label="Закрыть профиль"
          class="icon-button"
          :disabled="moderationBusy"
          @click="close"
        >
          <X :size="20" aria-hidden="true" />
        </button>
      </header>
      <p v-if="error" class="admin-error" role="alert">
        {{ error }}
        <button type="button" class="admin-quiet" @click="emit('retry')">
          Повторить
        </button>
      </p>
      <p v-else-if="busy && !data" class="admin-muted" role="status">
        Загрузка пользователя…
      </p>
      <template v-if="data">
        <div class="admin-user-meta">
          <span class="admin-status" :data-status="data.user.status">{{
            statusLabels[data.user.status]
          }}</span
          ><span>В сервисе с {{ labelTime(data.user.created_at) }} UTC</span>
        </div>
        <div
          v-if="data.user.signals.length"
          class="admin-signals"
          aria-label="Сигналы активности"
        >
          <span v-for="signal in data.user.signals" :key="signal">{{
            signalLabels[signal]
          }}</span>
        </div>
        <dl class="admin-stat-grid admin-inset">
          <div>
            <dt>Вызовы ИИ</dt>
            <dd>{{ number(data.usage.totals.requests) }}</dd>
          </div>
          <div>
            <dt>Новые чаты</dt>
            <dd>{{ number(data.activity.totals.chats) }}</dd>
          </div>
          <div>
            <dt>Токены</dt>
            <dd>{{ number(tokens(data.usage.totals)) }}</dd>
          </div>
          <div>
            <dt>Реплики</dt>
            <dd>{{ number(data.activity.totals.messages) }}</dd>
          </div>
        </dl>
        <div class="admin-chart-grid">
          <AdminChart
            title="Вызовы ИИ"
            :value="number(data.usage.totals.requests)"
            :days="data.usage.days.map((d) => d.day)"
            :series="[
              {
                label: 'Вызовы',
                values: data.usage.days.map((d) => d.requests),
              },
            ]"
          />
          <AdminChart
            title="Расход токенов"
            :value="number(tokens(data.usage.totals))"
            :days="data.usage.days.map((d) => d.day)"
            :series="[
              {
                label: 'Вход',
                values: data.usage.days.map((d) => d.input_tokens),
              },
              {
                label: 'Выход',
                tone: 'bronze',
                values: data.usage.days.map((d) => d.output_tokens),
              },
            ]"
          />
        </div>
        <details class="admin-module admin-disclosure">
          <summary>Детали использования</summary>
          <dl class="admin-stat-grid">
            <div>
              <dt>Ошибки</dt>
              <dd>{{ number(data.usage.totals.failed) }}</dd>
            </div>
            <div>
              <dt>Отказы фильтра</dt>
              <dd>{{ number(data.usage.totals.blocked) }}</dd>
            </div>
            <div>
              <dt>Задержка p95</dt>
              <dd>{{ latency(data.usage.totals.p95_latency_ms) }}</dd>
            </div>
            <div>
              <dt>Последний вызов</dt>
              <dd>{{ labelTime(data.user.last_request_at) }}</dd>
            </div>
          </dl>
          <AdminRank
            title="Токены по операциям"
            :rows="
              data.usage.groups.map((row) => ({
                key: row.key,
                label: labelKey(row.key),
                value: tokens(row),
              }))
            "
          />
        </details>
        <details class="admin-module admin-disclosure">
          <summary>
            История модерации <small>{{ data.moderation.length }}</small>
          </summary>
          <p v-if="!data.moderation.length" class="admin-muted">
            Действий пока нет.
          </p>
          <ol v-else class="admin-audit">
            <li v-for="(entry, index) in data.moderation" :key="index">
              <div>
                <strong>{{
                  entry.action === "ban" ? "Блокировка" : "Разблокировка"
                }}</strong
                ><time :datetime="entry.created_at"
                  >{{ labelTime(entry.created_at) }} UTC</time
                >
              </div>
              <p>{{ entry.reason }}</p>
            </li>
          </ol>
        </details>
        <footer
          v-if="data.user.status !== 'deleted' && id !== selfId"
          class="admin-moderation"
        >
          <form
            v-if="action"
            class="admin-inset"
            @submit.prevent="emit('moderate', action, reason)"
          >
            <label class="admin-field"
              >Причина {{ action === "ban" ? "блокировки" : "разблокировки"
              }}<textarea
                v-model="reason"
                required
                maxlength="1000"
                rows="3"
                :disabled="moderationBusy"
              />
            </label>
            <p v-if="moderationError" role="alert" class="admin-error">
              {{ moderationError }}
            </p>
            <div>
              <button
                type="button"
                class="admin-quiet"
                :disabled="moderationBusy"
                @click="
                  action = undefined;
                  reason = '';
                "
              >
                Отмена</button
              ><button
                type="submit"
                class="admin-button"
                :disabled="!reason.trim() || moderationBusy"
              >
                {{
                  moderationBusy
                    ? "Сохранение…"
                    : action === "ban"
                      ? "Подтвердить блокировку"
                      : "Подтвердить разблокировку"
                }}
              </button>
            </div>
          </form>
          <button
            v-else
            type="button"
            class="admin-button admin-moderate"
            :data-status="data.user.status"
            @click="action = data.user.status === 'banned' ? 'unban' : 'ban'"
          >
            <ShieldCheck
              v-if="data.user.status === 'banned'"
              :size="17"
              aria-hidden="true"
            /><Ban v-else :size="17" aria-hidden="true" />{{
              data.user.status === "banned" ? "Разблокировать" : "Заблокировать"
            }}
          </button>
        </footer>
      </template>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { Search, CalendarDays, RefreshCw, ChevronRight } from "@lucide/vue";
import { computed } from "vue";
import AdminOverview from "../components/admin/AdminOverview.vue";
import AdminPagination from "../components/admin/AdminPagination.vue";
import AdminUserDialog from "../components/admin/AdminUserDialog.vue";
import { useAdmin } from "../features/admin/useAdmin";
import {
  dollars,
  labelKey,
  labelTime,
  latency,
  number,
  recentDays,
  signalLabels,
  statusLabels,
} from "../features/admin/format";
import { useProfile } from "../features/profile/useProfile";
import "../styles/features/admin.css";

const state = useAdmin();
const { profile } = useProfile();
const {
  section,
  dates,
  range,
  dateError,
  idDraft,
  idError,
  userFilter,
  usageFilters,
  selected,
  eventStatus,
  eventUserId,
  userPage,
  eventPage,
  overview,
  usage,
  users,
  events,
  details,
  moderationBusy,
  moderationError,
} = state;
const sections = [
  { id: "overview", label: "Обзор" },
  { id: "users", label: "Пользователи" },
  { id: "events", label: "События" },
] as const;
const preset = computed(() =>
  [7, 14, 30].find((days) => {
    const period = recentDays(days);
    return (
      range.value.date_from === period.date_from &&
      range.value.date_to === period.date_to
    );
  }),
);
</script>

<template>
  <main class="admin-page">
    <header class="admin-heading">
      <h1>Мониторинг</h1>
      <div class="admin-tabs" role="group" aria-label="Раздел мониторинга">
        <button
          v-for="item in sections"
          :key="item.id"
          type="button"
          :aria-pressed="section === item.id"
          @click="section = item.id"
        >
          {{ item.label }}
        </button>
      </div>
    </header>

    <section class="admin-period admin-module" aria-label="Период статистики">
      <form class="admin-range" @submit.prevent="state.setRange(dates)">
        <CalendarDays :size="19" class="admin-muted" aria-hidden="true" />
        <label class="admin-field"
          >С <input v-model="dates.date_from" type="date" required
        /></label>
        <label class="admin-field"
          >По <input v-model="dates.date_to" type="date" required
        /></label>
        <button type="submit" class="admin-button">Применить</button
        ><span class="admin-muted admin-zone">UTC</span>
      </form>
      <div class="admin-presets" aria-label="Готовые периоды">
        <button
          v-for="days in [7, 14, 30]"
          :key="days"
          type="button"
          :aria-pressed="preset === days"
          @click="state.setRange(recentDays(days))"
        >
          {{ days }} дн.
        </button>
      </div>
      <p v-if="dateError" class="admin-error" role="alert">{{ dateError }}</p>
    </section>

    <template v-if="section === 'overview'">
      <p v-if="overview.error" class="admin-error" role="alert">
        {{ overview.error }}
        <button class="admin-quiet" @click="state.loadOverview">
          <RefreshCw :size="15" aria-hidden="true" /> Повторить
        </button>
      </p>
      <div
        v-else-if="overview.busy && !overview.data"
        class="admin-loading"
        role="status"
      >
        <span>Загрузка активности…</span>
        <div></div>
        <div></div>
      </div>
      <AdminOverview
        :dashboard="overview.data"
        :usage="usage.data"
        :usage-busy="usage.busy"
        :usage-error="usage.error"
        :filters="usageFilters"
        @retry="state.loadUsage"
      />
    </template>

    <section
      v-else-if="section === 'users'"
      class="admin-module admin-directory"
      aria-labelledby="admin-user-list-title"
    >
      <div class="admin-module-head">
        <h2 id="admin-user-list-title">Пользователи</h2>
        <span v-if="users.data" class="admin-muted">{{
          number(users.data.total)
        }}</span>
      </div>
      <div class="admin-directory-filters">
        <form class="admin-search" @submit.prevent="state.search">
          <label class="admin-field"
            >ID пользователя<input
              v-model="idDraft"
              type="search"
              maxlength="36"
              placeholder="UUID"
              :aria-invalid="Boolean(idError)"
              :aria-describedby="idError ? 'admin-id-error' : undefined"
              @search="!idDraft && state.search()"
          /></label>
          <button
            type="submit"
            class="admin-button"
            aria-label="Найти пользователя"
          >
            <Search :size="19" aria-hidden="true" />
          </button>
          <button
            v-if="idDraft || state.idSearch.value"
            type="button"
            class="admin-quiet"
            @click="
              idDraft = '';
              state.search();
            "
          >
            Сбросить
          </button>
        </form>
        <label class="admin-field"
          >Статус<select v-model="userFilter.status">
            <option value="">Все</option>
            <option value="active">Активные</option>
            <option value="banned">Заблокированные</option>
            <option value="deleted">Удалённые</option>
          </select></label
        >
        <label class="admin-field"
          >Сортировка<select v-model="userFilter.sort">
            <option value="cost">По расходу</option>
            <option value="tokens">По токенам</option>
            <option value="suspicion">По подозрительной активности</option>
            <option value="requests">По вызовам ИИ</option>
            <option value="chats">По чатам</option>
            <option value="newest">Сначала новые</option>
          </select></label
        >
        <label class="admin-check"
          ><input v-model="userFilter.suspicious" type="checkbox" /> Только с
          сигналами</label
        >
      </div>
      <p v-if="idError" id="admin-id-error" class="admin-error" role="alert">
        {{ idError }}
      </p>
      <p v-if="users.error" class="admin-error" role="alert">
        {{ users.error }}
        <button type="button" class="admin-quiet" @click="state.loadUsers">
          Повторить
        </button>
      </p>
      <p
        v-else-if="users.busy && !users.data"
        class="admin-muted"
        role="status"
      >
        Загрузка пользователей…
      </p>
      <p v-else-if="users.data && !users.data.items.length" class="admin-muted">
        Пользователи не найдены.
      </p>
      <div
        v-else-if="users.data"
        class="admin-table-frame"
        :aria-busy="users.busy"
      >
        <table class="admin-table admin-responsive-table">
          <thead>
            <tr>
              <th scope="col">Пользователь</th>
              <th scope="col">Статус</th>
              <th scope="col">Вызовы ИИ</th>
              <th scope="col">Чаты</th>
              <th scope="col">Расход</th>
              <th scope="col">Сигналы</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="account in users.data.items" :key="account.id">
              <th scope="row">
                <button
                  type="button"
                  class="admin-user-link"
                  @click="state.openUser(account.id)"
                >
                  <span>{{ account.display_name || "Без имени" }}</span
                  ><code>{{ account.id }}</code
                  ><ChevronRight :size="16" aria-hidden="true" />
                </button>
              </th>
              <td data-label="Статус">
                <span class="admin-status" :data-status="account.status">{{
                  statusLabels[account.status]
                }}</span>
              </td>
              <td data-label="Вызовы ИИ">{{ number(account.requests) }}</td>
              <td data-label="Чаты">{{ number(account.chats) }}</td>
              <td
                data-label="Расход"
                :title="`${number(account.tokens)} токенов`"
              >
                {{ dollars(account.cost_usd) }}
              </td>
              <td data-label="Сигналы">
                <div v-if="account.signals.length" class="admin-signals">
                  <span v-for="signal in account.signals" :key="signal">{{
                    signalLabels[signal]
                  }}</span>
                </div>
                <span v-else class="admin-muted">—</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <AdminPagination
        v-if="users.data"
        :page="userPage"
        :size="state.pageSize"
        :total="users.data.total"
        :busy="users.busy"
        @change="
          userPage = $event;
          state.loadUsers();
        "
      />
    </section>

    <section
      v-else
      class="admin-module admin-directory"
      aria-labelledby="admin-events-title"
    >
      <div class="admin-module-head">
        <h2 id="admin-events-title">События ИИ</h2>
        <span v-if="events.data" class="admin-muted">{{
          number(events.data.total)
        }}</span>
      </div>
      <div class="admin-filter-inline">
        <label class="admin-field"
          >Статус<select v-model="eventStatus">
            <option value="">Все</option>
            <option value="failed">Ошибки</option>
            <option value="blocked">Отказы фильтра</option>
            <option value="cancelled">Отмены</option>
          </select></label
        ><button
          v-if="eventUserId"
          type="button"
          class="admin-quiet"
          @click="eventUserId = ''"
        >
          Снять фильтр по пользователю
        </button>
      </div>
      <p v-if="events.error" class="admin-error" role="alert">
        {{ events.error }}
        <button type="button" class="admin-quiet" @click="state.loadEvents">
          Повторить
        </button>
      </p>
      <p
        v-else-if="events.busy && !events.data"
        class="admin-muted"
        role="status"
      >
        Загрузка событий…
      </p>
      <p
        v-else-if="events.data && !events.data.items.length"
        class="admin-muted"
      >
        Событий по этим фильтрам нет.
      </p>
      <div
        v-else-if="events.data"
        class="admin-table-frame"
        :aria-busy="events.busy"
      >
        <table class="admin-table admin-responsive-table">
          <thead>
            <tr>
              <th scope="col">Время UTC</th>
              <th scope="col">Операция</th>
              <th scope="col">Статус</th>
              <th scope="col">Токены</th>
              <th scope="col">Расход</th>
              <th scope="col">Задержка</th>
              <th scope="col">Пользователь</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in events.data.items" :key="entry.id">
              <th scope="row">{{ labelTime(entry.created_at) }}</th>
              <td data-label="Операция">
                {{ labelKey(entry.operation_type)
                }}<small class="admin-event-model"
                  >{{ entry.provider }} · {{ entry.model }}</small
                >
              </td>
              <td data-label="Статус">
                <span class="admin-status" :data-status="entry.status">{{
                  labelKey(entry.status)
                }}</span>
              </td>
              <td data-label="Токены">
                {{ number(entry.input_tokens + entry.output_tokens) }}
              </td>
              <td data-label="Расход">
                {{
                  entry.estimated_cost == null
                    ? "—"
                    : dollars(entry.estimated_cost)
                }}
              </td>
              <td data-label="Задержка">{{ latency(entry.latency_ms) }}</td>
              <td data-label="Пользователь">
                <button
                  type="button"
                  class="admin-quiet"
                  :title="entry.user_id"
                  @click="state.openUser(entry.user_id)"
                >
                  {{ entry.user_id.slice(0, 8) }}</button
                ><button
                  type="button"
                  class="admin-quiet"
                  @click="eventUserId = entry.user_id"
                >
                  Фильтр
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <AdminPagination
        v-if="events.data"
        :page="eventPage"
        :size="state.pageSize"
        :total="events.data.total"
        :busy="events.busy"
        @change="
          eventPage = $event;
          state.loadEvents();
        "
      />
    </section>

    <AdminUserDialog
      v-if="selected"
      :key="selected"
      :id="selected"
      :self-id="profile?.id"
      :data="details.data"
      :busy="details.busy"
      :error="details.error"
      :moderation-busy="moderationBusy"
      :moderation-error="moderationError"
      @close="state.closeUser"
      @retry="state.loadDetails"
      @moderate="state.moderate"
    />
  </main>
</template>

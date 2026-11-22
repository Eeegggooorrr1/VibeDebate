import { reactive, ref, shallowRef, watch } from "vue";
import { ApiError } from "../../api/http";
import {
  getAdminDashboard,
  getAdminEvents,
  getAdminUsage,
  getAdminUser,
  getAdminUsers,
  moderateAdminUser,
} from "../../api/admin";
import type {
  DateRange,
  UsageDimension,
  UsageSort,
  UserSort,
  UserStatus,
} from "../../api/admin-contracts";
import { recentDays } from "./format";

function resource<T>() {
  const data = shallowRef<T>();
  const busy = ref(false);
  const error = ref("");
  let sequence = 0;
  async function load(fetch: () => Promise<T>) {
    const version = ++sequence;
    busy.value = true;
    error.value = "";
    try {
      const value = await fetch();
      if (version === sequence) data.value = value;
    } catch (reason) {
      if (version === sequence) {
        data.value = undefined;
        error.value =
          reason instanceof Error
            ? reason.message
            : "Не удалось загрузить данные.";
      }
    } finally {
      if (version === sequence) busy.value = false;
    }
  }
  function clear() {
    ++sequence;
    data.value = undefined;
    busy.value = false;
    error.value = "";
  }
  return reactive({ data, busy, error, load, clear });
}

export function useAdmin() {
  const section = ref<"overview" | "users" | "events">("overview");
  const range = ref<DateRange>(recentDays(14));
  const dates = reactive({ ...range.value });
  const dateError = ref("");
  const idDraft = ref("");
  const idSearch = ref("");
  const idError = ref("");
  const userFilter = reactive({
    status: "" as UserStatus | "",
    suspicious: false,
    sort: "tokens" as UserSort,
  });
  const usageFilters = reactive({
    operation: "",
    provider: "",
    model: "",
    status: "",
    group_by: "operation" as UsageDimension,
    sort: "tokens" as UsageSort,
  });
  const eventStatus = ref("");
  const eventUserId = ref("");
  const pageSize = 25;
  const userPage = ref(0);
  const eventPage = ref(0);
  const selected = ref<string>();
  const moderationBusy = ref(false);
  const moderationError = ref("");
  const overview = resource<Awaited<ReturnType<typeof getAdminDashboard>>>();
  const usage = resource<Awaited<ReturnType<typeof getAdminUsage>>>();
  const users = resource<Awaited<ReturnType<typeof getAdminUsers>>>();
  const events = resource<Awaited<ReturnType<typeof getAdminEvents>>>();
  const details = resource<Awaited<ReturnType<typeof getAdminUser>>>();

  const loadOverview = () =>
    overview.load(() => getAdminDashboard(range.value));
  const loadUsage = () =>
    usage.load(() => getAdminUsage({ ...range.value, ...usageFilters }));
  const loadUsers = () =>
    users.load(() =>
      getAdminUsers({
        ...range.value,
        ...userFilter,
        status: userFilter.status || undefined,
        user_id: idSearch.value || undefined,
        limit: pageSize,
        offset: userPage.value * pageSize,
      }),
    );
  const loadEvents = () =>
    events.load(() =>
      getAdminEvents({
        ...range.value,
        status: eventStatus.value,
        user_id: eventUserId.value || undefined,
        limit: pageSize,
        offset: eventPage.value * pageSize,
      }),
    );
  const loadDetails = () => {
    const id = selected.value;
    return id
      ? details.load(() => getAdminUser(id, range.value))
      : Promise.resolve();
  };

  function refresh() {
    if (section.value === "overview") {
      void loadOverview();
      void loadUsage();
    } else if (section.value === "users") void loadUsers();
    else void loadEvents();
  }
  function setRange(value: DateRange) {
    dateError.value = "";
    const span = Date.parse(value.date_to) - Date.parse(value.date_from);
    if (!Number.isFinite(span) || span < 0 || span >= 366 * 86_400_000) {
      dateError.value = "Выберите период до 366 дней включительно.";
      return;
    }
    Object.assign(dates, value);
    range.value = { ...value };
    userPage.value = 0;
    eventPage.value = 0;
    refresh();
  }
  function search() {
    idError.value = "";
    const id = idDraft.value.trim().toLowerCase();
    if (id && !/^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/.test(id)) {
      idError.value = "Введите полный ID пользователя.";
      return;
    }
    idSearch.value = id;
    userPage.value = 0;
    void loadUsers();
  }
  function openUser(id: string) {
    details.clear();
    moderationError.value = "";
    selected.value = id;
    void loadDetails();
  }
  function closeUser() {
    if (!moderationBusy.value) {
      selected.value = undefined;
      details.clear();
    }
  }
  async function moderate(action: "ban" | "unban", reason: string) {
    if (!selected.value || moderationBusy.value || !reason.trim()) return false;
    moderationBusy.value = true;
    moderationError.value = "";
    try {
      await moderateAdminUser(selected.value, action, reason.trim());
      await Promise.all([
        loadDetails(),
        section.value === "users" ? loadUsers() : Promise.resolve(),
      ]);
      return true;
    } catch (error) {
      moderationError.value =
        error instanceof ApiError && error.status === 404
          ? "Аккаунт недоступен в Keycloak."
          : error instanceof Error
            ? error.message
            : "Не удалось изменить блокировку.";
      return false;
    } finally {
      moderationBusy.value = false;
    }
  }

  watch(section, refresh, { immediate: true });
  watch(usageFilters, () => {
    if (section.value === "overview") void loadUsage();
  });
  watch(userFilter, () => {
    userPage.value = 0;
    if (section.value === "users") void loadUsers();
  });
  watch([eventStatus, eventUserId], () => {
    eventPage.value = 0;
    if (section.value === "events") void loadEvents();
  });

  return {
    section,
    range,
    dates,
    dateError,
    setRange,
    idDraft,
    idSearch,
    idError,
    search,
    userFilter,
    usageFilters,
    eventStatus,
    eventUserId,
    userPage,
    eventPage,
    pageSize,
    overview,
    usage,
    users,
    events,
    loadOverview,
    loadUsage,
    loadUsers,
    loadEvents,
    details,
    selected,
    loadDetails,
    openUser,
    closeUser,
    moderate,
    moderationBusy,
    moderationError,
  };
}

import { createRouter, createWebHistory } from "vue-router";
import { useSession } from "../auth/session";
import { useProfile } from "../features/profile/useProfile";
import DashboardPage from "../pages/DashboardPage.vue";
import WelcomePage from "../pages/WelcomePage.vue";

const debatePage = () => import("../pages/DebatePage.vue");
const profilePage = () => import("../pages/ProfilePage.vue");

export function makeRouter() {
  const router = createRouter({
    history: createWebHistory(),
    routes: [
      { path: "/", name: "welcome", component: WelcomePage },
      { path: "/auth/callback", redirect: "/debates" },
      {
        path: "/payments/return",
        name: "payment-return",
        component: () => import("../pages/PaymentReturnPage.vue"),
      },
      {
        path: "/games",
        name: "game-lobby",
        component: () => import("../pages/GameLobbyPage.vue"),
        meta: { authenticated: true },
      },
      {
        path: "/games/:id",
        name: "game",
        component: () => import("../pages/DebateGamePage.vue"),
        meta: { authenticated: true },
      },
      {
        path: "/debates",
        name: "debates",
        component: DashboardPage,
        meta: { authenticated: true },
      },
      {
        path: "/debates/new",
        name: "new-debate",
        component: () => import("../pages/NewDebatePage.vue"),
        meta: { authenticated: true },
      },
      {
        path: "/debates/:id/chats/:chatId?",
        name: "debate-chat",
        component: debatePage,
        meta: { authenticated: true },
      },
      {
        path: "/debates/:id",
        name: "debate-workspace",
        component: debatePage,
        meta: { authenticated: true },
      },
      {
        path: "/onboarding",
        name: "onboarding",
        component: profilePage,
        props: { onboarding: true },
        meta: { authenticated: true },
      },
      {
        path: "/admin",
        name: "admin",
        component: () => import("../pages/AdminPage.vue"),
        meta: { authenticated: true, admin: true },
      },
      {
        path: "/profile",
        name: "profile",
        component: profilePage,
        meta: { authenticated: true },
      },
      { path: "/:pathMatch(.*)*", redirect: "/" },
    ],
  });
  router.beforeEach(async (to) => {
    if (to.name === "payment-return") return true;
    const { authenticated } = useSession();
    if (!authenticated.value)
      return to.meta.authenticated ? { name: "welcome" } : true;
    const state = useProfile();
    if (!state.profile.value) await state.load();
    if (!state.profile.value)
      return to.name === "profile" ? true : { name: "profile" };
    if (to.meta.admin)
      return state.profile.value.roles?.includes("admin")
        ? true
        : { name: "debates" };
    if (!state.profile.value.onboardingCompleted)
      return to.name === "onboarding" ||
        to.name === "debate-workspace" ||
        to.name === "debate-chat" ||
        to.name === "game-lobby" ||
        to.name === "game" ||
        (to.name === "new-debate" && to.query.mode === "auto")
        ? true
        : { name: "onboarding" };
    return to.name === "welcome" || to.name === "onboarding"
      ? { name: "debates" }
      : true;
  });
  return router;
}

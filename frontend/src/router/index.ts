import { createRouter, createWebHistory } from "vue-router";
import { useSession } from "../auth/session";
import { useProfile } from "../features/profile/useProfile";
import DashboardPage from "../pages/DashboardPage.vue";
import NewDebatePage from "../pages/NewDebatePage.vue";
import DebatePage from "../pages/DebatePage.vue";
import WelcomePage from "../pages/WelcomePage.vue";
import ProfilePage from "../pages/ProfilePage.vue";

export function makeRouter() {
  const router = createRouter({
    history: createWebHistory(),
    routes: [
      { path: "/", name: "welcome", component: WelcomePage },
      { path: "/auth/callback", redirect: "/debates" },
      {
        path: "/debates",
        name: "debates",
        component: DashboardPage,
        meta: { authenticated: true },
      },
      {
        path: "/debates/new",
        name: "new-debate",
        component: NewDebatePage,
        meta: { authenticated: true },
      },
      {
        path: "/debates/:id/chats/:chatId?",
        name: "debate-chat",
        component: DebatePage,
        meta: { authenticated: true },
      },
      {
        path: "/debates/:id",
        name: "debate-workspace",
        component: DebatePage,
        meta: { authenticated: true },
      },
      {
        path: "/onboarding",
        name: "onboarding",
        component: ProfilePage,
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
        component: ProfilePage,
        meta: { authenticated: true },
      },
      { path: "/:pathMatch(.*)*", redirect: "/" },
    ],
  });
  router.beforeEach(async (to) => {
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
        (to.name === "new-debate" && to.query.mode === "auto")
        ? true
        : { name: "onboarding" };
    return to.name === "welcome" || to.name === "onboarding"
      ? { name: "debates" }
      : true;
  });
  return router;
}

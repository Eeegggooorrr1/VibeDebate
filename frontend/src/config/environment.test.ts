import { afterEach, describe, expect, it, vi } from "vitest";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("explicit frontend configuration", () => {
  it("rejects a missing Keycloak URL instead of using localhost", async () => {
    vi.stubEnv("VITE_KEYCLOAK_URL", "");
    vi.resetModules();
    await expect(import("./environment")).rejects.toThrow("VITE_KEYCLOAK_URL");
  });

  it("uses the supplied server and client configuration", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "/custom/api/");
    vi.stubEnv("VITE_KEYCLOAK_URL", "https://identity.example.test/");
    vi.stubEnv("VITE_KEYCLOAK_REALM", "custom");
    vi.stubEnv("VITE_KEYCLOAK_CLIENT_ID", "custom-web");
    vi.resetModules();
    const { environment } = await import("./environment");
    expect(environment).toEqual({
      apiBaseUrl: "/custom/api",
      keycloak: {
        url: "https://identity.example.test",
        realm: "custom",
        clientId: "custom-web",
      },
    });
  });
});

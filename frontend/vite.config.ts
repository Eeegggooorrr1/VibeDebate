import { defineConfig } from "vitest/config";
import vue from "@vitejs/plugin-vue";
import { loadEnv } from "vite";
import { fileURLToPath } from "node:url";

const envDir = fileURLToPath(new URL("..", import.meta.url));

function required(value: string | undefined, name: string): string {
  if (!value?.trim()) throw new Error(`Missing environment variable: ${name}`);
  return value.trim();
}

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, envDir, "");
  for (const name of [
    "VITE_API_BASE_URL",
    "VITE_KEYCLOAK_URL",
    "VITE_KEYCLOAK_REALM",
    "VITE_KEYCLOAK_CLIENT_ID",
  ])
    required(env[name], name);
  const serving = command === "serve" && mode !== "test";
  const port = serving
    ? Number(required(env.VITE_DEV_SERVER_PORT, "VITE_DEV_SERVER_PORT"))
    : undefined;
  if (serving && (!Number.isInteger(port) || port! < 1 || port! > 65535))
    throw new Error(
      "VITE_DEV_SERVER_PORT must be an integer between 1 and 65535",
    );

  return {
    envDir,
    plugins: [vue()],
    server: serving
      ? {
          port,
          strictPort: true,
          proxy: {
            "/api": {
              target: required(env.API_PROXY_TARGET, "API_PROXY_TARGET"),
              configure(proxy) {
                proxy.on("proxyReq", (outgoing, incoming) => {
                  outgoing.setHeader(
                    "X-Forwarded-For",
                    incoming.socket.remoteAddress ?? "",
                  );
                  outgoing.setHeader("X-Forwarded-Proto", "http");
                });
              },
            },
          },
        }
      : undefined,
    test: {
      environment: "jsdom",
      include: ["src/**/*.test.ts"],
      clearMocks: true,
    },
  };
});

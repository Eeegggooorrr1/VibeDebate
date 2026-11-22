function required(value: string | undefined, name: string): string {
  if (!value?.trim()) throw new Error(`Не задан параметр ${name}.`);
  return value.trim();
}

function httpUrl(value: string): string {
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol))
    throw new Error("Некорректный адрес сервера входа.");
  return url.href.replace(/\/$/, "");
}

export const environment = {
  apiBaseUrl: required(
    import.meta.env.VITE_API_BASE_URL,
    "VITE_API_BASE_URL",
  ).replace(/\/$/, ""),
  keycloak: {
    url: httpUrl(
      required(import.meta.env.VITE_KEYCLOAK_URL, "VITE_KEYCLOAK_URL"),
    ),
    realm: required(import.meta.env.VITE_KEYCLOAK_REALM, "VITE_KEYCLOAK_REALM"),
    clientId: required(
      import.meta.env.VITE_KEYCLOAK_CLIENT_ID,
      "VITE_KEYCLOAK_CLIENT_ID",
    ),
  },
};

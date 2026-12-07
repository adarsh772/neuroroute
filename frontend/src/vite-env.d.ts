/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_URL?: string
  readonly VITE_API_BASE_URL?: string
  readonly VITE_HEALTH_POLL_MS?: string
  readonly VITE_REQUEST_TIMEOUT_MS?: string
  readonly VITE_BENCHMARK_TIMEOUT_MS?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

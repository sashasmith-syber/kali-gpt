export default {
  accountId: "1ee4dd11994c29e19909da7eae2ad434",
  worker: {
    name: "kali-gpt-atlas",
    compatibilityDate: "2026-12-28",
    workersDev: false,
    previewUrls: false,
    domains: ["atlas.spideragent-ssmith.org"],
    assets: {
      htmlHandling: "auto-trailing-slash",
      notFoundHandling: "404-page",
    },
    observability: {
      enabled: true,
      logs: { enabled: true },
      traces: { enabled: true },
    },
  },
};

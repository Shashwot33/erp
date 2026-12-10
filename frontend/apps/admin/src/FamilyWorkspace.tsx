import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, Suspense } from "react";
import { I18nextProvider } from "react-i18next";

const FamilyApp = lazy(async () => {
  const [{ App }, { createFamilyLanguage }] = await Promise.all([
    import("../../portal/src/App"),
    import("../../portal/src/i18n"),
    import("../../portal/src/styles.css"),
  ]);
  const i18n = await createFamilyLanguage();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 30000 } } });

  return {
    default: () => (
      <I18nextProvider i18n={i18n}>
        <QueryClientProvider client={client}>
          <App staffUrl="/" languageKey="sansar-language" />
        </QueryClientProvider>
      </I18nextProvider>
    ),
  };
});

export function FamilyWorkspace() {
  return <Suspense fallback={null}><FamilyApp /></Suspense>;
}

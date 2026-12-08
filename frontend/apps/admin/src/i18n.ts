import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./locales/en.json";
import ne from "./locales/ne.json";

export const resources = { en: { translation: en }, ne: { translation: ne } };

export async function initializeLanguage(): Promise<void> {
  await i18n.use(initReactI18next).init({
    resources,
    lng: localStorage.getItem("sansar-language") === "ne" ? "ne" : "en",
    fallbackLng: "en",
    supportedLngs: ["en", "ne"],
    interpolation: { escapeValue: false },
  });
}

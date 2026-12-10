import i18n, { createInstance } from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./en.json";
import ne from "./ne.json";

export async function initializeLanguage(instance = i18n, languageKey = "portal-language"): Promise<void> {
  await instance.use(initReactI18next).init({
    resources: { en: { translation: en }, ne: { translation: ne } },
    lng: localStorage.getItem(languageKey) === "ne" ? "ne" : "en",
    fallbackLng: "en",
    interpolation: { escapeValue: false },
  });
}

export async function createFamilyLanguage() {
  const instance = createInstance();
  await initializeLanguage(instance, "sansar-language");
  return instance;
}

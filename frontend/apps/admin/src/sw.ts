/// <reference lib="webworker" />
import { registerFamilyWorker } from "../../portal/src/familyWorker";

declare const self: ServiceWorkerGlobalScope & {
  __WB_MANIFEST: Array<{ revision: string | null; url: string }>;
};

registerFamilyWorker(self, self.__WB_MANIFEST, "/family");

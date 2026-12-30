import { beforeEach } from "vitest";

import { setLanguage } from "./i18n";

// I test descrivono l'interfaccia in italiano; quelli sull'inglese lo scelgono da soli.
beforeEach(() => setLanguage("it"));

import "./styles.css";

import { MuseumApp } from "./app";

const root = document.querySelector<HTMLElement>("#app");
if (root === null) throw new Error("UI_ELEMENT_MISSING: #app");

const app = new MuseumApp(root);
void app.start();

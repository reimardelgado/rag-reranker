import { render } from "preact";
import "@fontsource/alegreya/latin-600.css";
import "@fontsource/alegreya-sans/latin-400.css";
import "@fontsource/alegreya-sans/latin-500.css";
import "@fontsource/alegreya-sans/latin-700.css";
import "@fontsource/red-hat-mono/latin-500.css";
import "./styles.css";
import { AdminApi } from "./lib/api";
import { Root } from "./components/Root";

render(<Root api={new AdminApi({ base: "/admin/v1" })} />, document.getElementById("app")!);

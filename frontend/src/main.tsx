import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { AccountProvider } from "./state/account";
import { StoreProvider } from "./state/store";
import "./styles/index.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AccountProvider>
      <StoreProvider>
        <App />
      </StoreProvider>
    </AccountProvider>
  </StrictMode>,
);

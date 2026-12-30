import { useMutation, useQueryClient } from "@tanstack/react-query";
import type { FormEvent } from "react";

import { api, type AuthSession } from "./api";
import { Drawing } from "./Drawing";
import { t } from "./i18n";
import { ErrorText } from "./shared";

export function LoginPage() {
  const queryClient = useQueryClient();
  const login = useMutation({
    mutationFn: api.login,
    gcTime: 0, // la password non resta nella memoria delle richieste
    onSuccess: (session: AuthSession) => queryClient.setQueryData(["auth"], session),
  });

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    login.mutate({
      username: String(data.get("username") ?? ""),
      password: String(data.get("password") ?? ""),
    });
  };

  return (
    <section aria-labelledby="login" className="login">
      <div className="drawing">
        <Drawing />
        <p>
          {t("Analizza un'applicazione autorizzata e ricavane un progetto da ricostruire, con le prove.")}
        </p>
      </div>
      <div>
        <h1 id="login">{t("Accesso a Replilab")}</h1>
        <p className="hint">{t("Accesso riservato all'amministratore locale.")}</p>
        <form onSubmit={submit}>
          <label>
            {t("Nome utente")}
            <input name="username" autoComplete="username" maxLength={80} required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              maxLength={200}
              required
            />
          </label>
          <button disabled={login.isPending}>{t("Accedi")}</button>
        </form>
        <ErrorText error={login.error} />
      </div>
    </section>
  );
}

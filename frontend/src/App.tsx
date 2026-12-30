import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, Route, Routes } from "react-router";

import { ActionsPage } from "./ActionsPage";
import { api, setSessionProblemHandler } from "./api";
import { BlueprintPage } from "./BlueprintPage";
import { ComparisonPage } from "./ComparisonPage";
import { DashboardPage } from "./DashboardPage";
import { DiagramsPage } from "./DiagramsPage";
import { DiscoveryPage } from "./DiscoveryPage";
import { getLanguage, setLanguage, t, type Language } from "./i18n";
import { LoginPage } from "./LoginPage";
import { ModelPage } from "./ModelPage";
import { PagesPage } from "./PagesPage";
import { ProjectLayout } from "./ProjectLayout";
import { ProjectPage } from "./ProjectPage";
import { ErrorText } from "./shared";

export function App() {
  const queryClient = useQueryClient();
  const [language, showLanguage] = useState(getLanguage);
  const auth = useQuery({
    queryKey: ["auth"],
    queryFn: api.me,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["auth"] }),
  });

  useEffect(() => {
    setSessionProblemHandler(() => void queryClient.invalidateQueries({ queryKey: ["auth"] }));
    return () => setSessionProblemHandler(() => {});
  }, [queryClient]);

  useEffect(() => {
    // Senza sessione non devono restare in memoria i dati di chi l'ha chiusa.
    if (auth.data === null) {
      queryClient.removeQueries({
        predicate: (query) => query.queryKey[0] !== "auth",
      });
    }
  }, [auth.data, queryClient]);

  const other: Language = language === "it" ? "en" : "it";
  const changeLanguage = () => {
    setLanguage(other);
    showLanguage(other);
    // Anche i testi già ricevuti dall'API vanno riletti nella nuova lingua.
    void queryClient.invalidateQueries();
  };

  let content;
  if (auth.isPending) {
    content = <p>{t("Controllo accesso…")}</p>;
  } else if (auth.data === null) {
    content = <LoginPage />;
  } else if (auth.error && !auth.data) {
    content = <ErrorText error={auth.error} />;
  } else {
    content = (
      <Routes>
        <Route index element={<DashboardPage />} />
        <Route path="projects/:id" element={<ProjectLayout />}>
          <Route index element={<ProjectPage />} />
          <Route path="discovery" element={<DiscoveryPage />} />
          <Route path="pages" element={<PagesPage />} />
          <Route path="actions" element={<ActionsPage />} />
          <Route path="model" element={<ModelPage />} />
          <Route path="diagrams" element={<DiagramsPage />} />
          <Route path="blueprint" element={<BlueprintPage />} />
          <Route path="comparison" element={<ComparisonPage />} />
        </Route>
        <Route
          path="*"
          element={
            <>
              <h1>{t("Pagina non trovata")}</h1>
              <Link to="/">{t("Torna alla dashboard")}</Link>
            </>
          }
        />
      </Routes>
    );
  }

  return (
    <>
      <header>
        <div className="session">
          <Link to="/" className="brand">
            <img src="/icon.svg" alt="" />
            Replilab
          </Link>
          <div>
            {auth.data && <span className="hint">{auth.data.username}</span>}
            <button className="secondary" lang={other} onClick={changeLanguage}>
              {other === "en" ? "English" : "Italiano"}
            </button>
            {auth.data && (
              <button
                className="secondary"
                disabled={logout.isPending}
                onClick={() => logout.mutate()}
              >
                {t("Esci")}
              </button>
            )}
          </div>
        </div>
      </header>
      <main key={language}>{content}</main>
    </>
  );
}

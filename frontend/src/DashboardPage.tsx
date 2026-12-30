import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router";

import { api } from "./api";
import { t } from "./i18n";
import { ProjectForm } from "./ProjectForm";
import { SystemStatus } from "./SystemStatus";

function targetCount(count: number): string {
  if (count === 0) return t("Nessun target");
  return count === 1 ? t("1 target") : t("{count} target", { count });
}

export function DashboardPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const projects = useQuery({
    queryKey: ["projects"],
    queryFn: api.listProjects,
    retry: false,
  });
  const create = useMutation({
    mutationFn: api.createProject,
    onSuccess: async (project) => {
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      await navigate(`/projects/${project.id}`);
    },
  });

  return (
    <>
      <h1>Dashboard</h1>
      <section aria-labelledby="projects">
        <h2 id="projects">{t("Progetti")}</h2>
        {projects.isPending && <p>{t("Caricamento…")}</p>}
        {projects.isError && (
          <p role="alert" className="problem">
            {projects.error.message}
          </p>
        )}
        {projects.isSuccess && projects.data.length === 0 && <p>{t("Nessun progetto.")}</p>}
        {projects.isSuccess && projects.data.length > 0 && (
          <ul className="list projects">
            {projects.data.map((project) => (
              <li key={project.id}>
                <Link to={`/projects/${project.id}`} aria-label={project.name}>
                  {project.name}
                  <span className="hint">{targetCount(project.targets.length)}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-labelledby="new-project">
        <h2 id="new-project">{t("Nuovo progetto")}</h2>
        <ProjectForm
          submitLabel={t("Crea progetto")}
          pending={create.isPending}
          error={create.error}
          onSubmit={create.mutate}
        />
      </section>
      <SystemStatus />
    </>
  );
}

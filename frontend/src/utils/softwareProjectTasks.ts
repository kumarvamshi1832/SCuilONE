/**
 * Project-task lookups for time entries. An entry carries only `project_task_id` (no title and no
 * project), and tasks can only be listed per project, so names are resolved from those lists.
 */
import type { ProjectTask } from "../types/softwareLifecycle";

export interface DirectoryProjectTask extends ProjectTask {
  project_id: string;
}

/** The largest page the task list endpoint accepts. */
export const PROJECT_TASK_PAGE_SIZE = 500;

type TaskPageLoader = (
  projectId: string,
  params: { limit: number; offset: number }
) => Promise<ProjectTask[]>;

/** Every task of one project, following pages so large projects are not cut off. */
export async function loadProjectTaskPages(
  projectId: string,
  loadPage: TaskPageLoader
): Promise<DirectoryProjectTask[]> {
  const tasks: DirectoryProjectTask[] = [];
  for (let offset = 0; ; offset += PROJECT_TASK_PAGE_SIZE) {
    const page = await loadPage(projectId, { limit: PROJECT_TASK_PAGE_SIZE, offset });
    if (!Array.isArray(page)) throw new Error("The task list response was not a list.");
    tasks.push(...page.map((task) => ({ ...task, project_id: projectId })));
    if (page.length < PROJECT_TASK_PAGE_SIZE) return tasks;
  }
}

/**
 * Marks a project Completed once its progress is full.
 *
 * The API keeps progress at 95% until the status itself is Completed (then 100%), so 95% is "full".
 * Completed cannot be undone, so every count must also agree that nothing is open. Only Active
 * projects qualify, because the API accepts Completed from no other status. The server re-checks
 * sprints, tasks, phases and technical milestones and refuses the change if anything is still open.
 */
import type { ProjectHealthResponse } from "../types/softwareLifecycle";
import type { SoftwareProject } from "../types/softwareProject";

/** The highest progress the API reports before a project is Completed. */
export const FULL_PROGRESS_BEFORE_COMPLETION = 95;

/** Check on the list data, so health is only requested for projects that look finished. */
export function mightBeFinished(project: SoftwareProject): boolean {
  const { total_milestones: milestones, completed_milestones: milestonesDone } = project;
  return (
    project.status === "Active" &&
    (project.progress_percentage ?? 0) >= FULL_PROGRESS_BEFORE_COMPLETION &&
    // Missing counts mean "unknown", never "nothing open".
    project.open_tasks === 0 &&
    project.active_sprints === 0 &&
    milestones !== undefined &&
    milestonesDone !== undefined &&
    milestonesDone >= milestones
  );
}

export function isDeliveryFinished(project: SoftwareProject, health: ProjectHealthResponse): boolean {
  if (!mightBeFinished(project)) return false;
  if (health.tasks.completed < health.tasks.total) return false;
  if (health.milestones.completed < health.milestones.total) return false;
  return health.phases.every((phase) => phase.status === "Completed");
}

export interface AutoCompleteResult {
  completed: SoftwareProject[];
  failed: { name: string; reason: string }[];
}

export async function completeFinishedProjects(
  projects: SoftwareProject[],
  api: {
    getHealth: (projectId: string) => Promise<ProjectHealthResponse>;
    markCompleted: (projectId: string) => Promise<SoftwareProject>;
    describeError: (error: unknown) => string;
  }
): Promise<AutoCompleteResult> {
  const result: AutoCompleteResult = { completed: [], failed: [] };
  // One at a time: the list is short, and each change is permanent.
  for (const project of projects.filter(mightBeFinished)) {
    try {
      if (!isDeliveryFinished(project, await api.getHealth(project.id))) continue;
      result.completed.push(await api.markCompleted(project.id));
    } catch (error) {
      result.failed.push({ name: project.name, reason: api.describeError(error) });
    }
  }
  return result;
}

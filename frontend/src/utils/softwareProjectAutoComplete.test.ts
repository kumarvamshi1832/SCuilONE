/* Standalone assertion script (no test runner in this project). */
import { completeFinishedProjects, isDeliveryFinished, mightBeFinished } from "./softwareProjectAutoComplete";
import type { ProjectHealthResponse } from "../types/softwareLifecycle";
import type { SoftwareProject } from "../types/softwareProject";

function check(condition: boolean, message: string): void {
  if (!condition) throw new Error(`FAILED: ${message}`);
}

const project = (over: Partial<SoftwareProject> = {}) =>
  ({
    id: "p1",
    name: "Sample",
    status: "Active",
    progress_percentage: 95,
    open_tasks: 0,
    active_sprints: 0,
    total_milestones: 0,
    completed_milestones: 0,
    ...over,
  }) as SoftwareProject;

const health = (over: Record<string, unknown> = {}) =>
  ({
    tasks: { total: 0, completed: 0 },
    milestones: { total: 0, completed: 0 },
    phases: [],
    ...over,
  }) as unknown as ProjectHealthResponse;

async function main() {
  check(isDeliveryFinished(project(), health()), "full progress and nothing open");
  for (const status of ["Planned", "On Hold", "Completed", "Cancelled"]) {
    check(!mightBeFinished(project({ status })), `${status} projects are left alone`);
  }
  check(!mightBeFinished(project({ open_tasks: 1 })), "open task blocks");
  check(!mightBeFinished(project({ active_sprints: 1 })), "open sprint blocks");
  check(!mightBeFinished(project({ open_tasks: undefined })), "unknown task count blocks");

  check(!mightBeFinished(project({ progress_percentage: 67 })), "progress below full blocks");
  check(!mightBeFinished(project({ progress_percentage: 0 })), "a project with no work is not finished");
  check(!mightBeFinished(project({ total_milestones: 2, completed_milestones: 1 })), "open billing milestone blocks");
  check(!mightBeFinished(project({ total_milestones: undefined })), "unknown milestone count blocks");
  check(!isDeliveryFinished(project(), health({ tasks: { total: 3, completed: 2 } })), "open project task blocks");
  check(!isDeliveryFinished(project(), health({ milestones: { total: 1, completed: 0 } })), "open milestone blocks");
  check(!isDeliveryFinished(project(), health({ phases: [{ status: "Active" }] })), "open phase blocks");

  const completedIds: string[] = [];
  const result = await completeFinishedProjects(
    [project({ id: "done" }), project({ id: "busy", open_tasks: 2 }), project({ id: "refused", name: "Refused" })],
    {
      getHealth: async () => health(),
      markCompleted: async (id) => {
        if (id === "refused") throw new Error("1 phase is not Completed");
        completedIds.push(id);
        return project({ id, status: "Completed" });
      },
      describeError: (error) => (error as Error).message,
    }
  );
  check(completedIds.join() === "done", "only the finished project is completed");
  check(result.completed.length === 1, "completed project returned");
  check(result.failed[0]?.name === "Refused" && result.failed[0].reason.includes("phase"), "refusal reported");

  console.log("softwareProjectAutoComplete tests passed");
}

// A failed check rejects, which makes node exit with an error.
void main();

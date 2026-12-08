import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { listProjectTasks } from "../services/softwareLifecycleService";
import { extractBackendDetail } from "../services/softwareRequestManager";
import { loadProjectTaskPages, type DirectoryProjectTask } from "../utils/softwareProjectTasks";

const PARALLEL_PROJECTS = 4;

/**
 * Caches each project's task list for the lifetime of the page.
 *
 * - `neededProjectIds` (a selected project) are loaded straight away.
 * - `unresolvedTaskIds` (task ids seen on time entries) make the hook walk the remaining projects a
 *   few at a time until every id has a name or there is no project left to look in.
 */
export function useProjectTaskDirectory(
  projectIds: string[],
  neededProjectIds: string[],
  unresolvedTaskIds: string[]
) {
  const [tasksByProject, setTasksByProject] = useState<Record<string, DirectoryProjectTask[]>>({});
  const [errorsByProject, setErrorsByProject] = useState<Record<string, string>>({});
  const requested = useRef(new Set<string>());
  // Bumped when a batch settles, so the next batch can start.
  const [settled, setSettled] = useState(0);
  const inFlight = useRef(0);

  const taskMap = useMemo(() => {
    const map = new Map<string, DirectoryProjectTask>();
    Object.values(tasksByProject).forEach((tasks) => tasks.forEach((task) => map.set(task.id, task)));
    return map;
  }, [tasksByProject]);

  const load = useCallback(async (projectId: string) => {
    requested.current.add(projectId);
    inFlight.current += 1;
    try {
      const tasks = await loadProjectTaskPages(projectId, listProjectTasks);
      setTasksByProject((prev) => ({ ...prev, [projectId]: tasks }));
      setErrorsByProject((prev) => {
        if (!(projectId in prev)) return prev;
        const next = { ...prev };
        delete next[projectId];
        return next;
      });
    } catch (err) {
      setErrorsByProject((prev) => ({ ...prev, [projectId]: extractBackendDetail(err) }));
    } finally {
      inFlight.current -= 1;
      setSettled((count) => count + 1);
    }
  }, []);

  const neededKey = neededProjectIds.filter(Boolean).join(",");
  useEffect(() => {
    neededKey
      .split(",")
      .filter((id) => id && !requested.current.has(id))
      .forEach((id) => void load(id));
  }, [neededKey, load]);

  const hasUnresolved = unresolvedTaskIds.some((id) => !taskMap.has(id));
  useEffect(() => {
    if (!hasUnresolved || inFlight.current > 0) return;
    projectIds
      .filter((id) => !requested.current.has(id))
      .slice(0, PARALLEL_PROJECTS)
      .forEach((id) => void load(id));
  }, [hasUnresolved, projectIds, settled, load]);

  /** Reload projects already fetched (after time changes their actual hours, or after an error). */
  const reload = useCallback(
    (projectId: string) => {
      if (projectId) void load(projectId);
    },
    [load]
  );

  return { tasksByProject, taskMap, errorsByProject, reload };
}

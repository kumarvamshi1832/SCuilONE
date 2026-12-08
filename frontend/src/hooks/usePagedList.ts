import { useEffect, useState } from "react";

/**
 * Client-side paging over an already filtered list.
 * `resetKey` is the current search and filters: changing them returns to the first page.
 */
export function usePagedList<T>(items: T[], resetKey: string, pageSize = 10) {
  const [page, setPage] = useState(1);

  useEffect(() => {
    setPage(1);
  }, [resetKey]);

  // Stay on a page that exists when rows are removed
  const totalPages = Math.max(1, Math.ceil(items.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const pageItems = items.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  return { pageItems, currentPage, pageSize, setPage };
}

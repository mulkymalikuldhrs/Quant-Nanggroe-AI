import { redirect } from "next/navigation";

/**
 * Colony management now lives on /agents, next to the agent roster it
 * operates on. The route stays as a redirect so existing bookmarks and
 * links do not 404.
 */
export default function ColonyPage() {
  redirect("/agents");
}

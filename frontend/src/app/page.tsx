import { redirect } from "next/navigation";

/** "/" has no page of its own: the claim queue is the home screen. */
export default function Home() {
  redirect("/claims");
}

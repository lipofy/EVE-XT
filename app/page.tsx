import { redirect } from "next/navigation";

// middleware routes "/" by session; this is just a fallback
export default function Home() {
  redirect("/feed");
}

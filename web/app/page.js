"use client";

import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { forgetToken, hasToken } from "./api";
import Chat from "./chat";
import Login from "./login";
import { pageOf, pathOf } from "./pages";
import ProfilePage from "./profile_page";
import { forgetChat } from "./visit";

export default function Page() {
  const [loggedIn, setLoggedIn] = useState(null); // null: we have not looked yet
  const page = pageOf(usePathname());

  useEffect(() => setLoggedIn(hasToken()), []);

  // Changes the page and its address without loading anything again.
  const go = (next) => { if (next !== page) window.history.pushState(null, "", pathOf(next)); };

  function logOut() {
    forgetToken();
    forgetChat();
    go("home");
    setLoggedIn(false);
  }

  if (loggedIn === null) return null;
  if (!loggedIn) return <Login onLogIn={() => setLoggedIn(true)} />;
  if (page === "profile") return <ProfilePage onClose={() => go("home")} onLogOut={logOut} />;
  return <Chat page={page} onLogOut={logOut} />;
}

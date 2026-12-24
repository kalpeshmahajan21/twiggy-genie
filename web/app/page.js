"use client";

import { useEffect, useState } from "react";
import { forgetToken, hasToken } from "./api";
import Chat from "./chat";
import Login from "./login";

export default function Page() {
  const [loggedIn, setLoggedIn] = useState(null); // null: we have not looked yet

  useEffect(() => setLoggedIn(hasToken()), []);

  function logOut() {
    forgetToken();
    setLoggedIn(false);
  }

  if (loggedIn === null) return null;
  return loggedIn ? <Chat onLogOut={logOut} /> : <Login onLogIn={() => setLoggedIn(true)} />;
}

import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { ArrowRight } from "lucide-react";
import { api, ApiError, type User } from "./api";
import { Brand, useSubmit } from "./shared";
import Workspace from "./Workspace";
import "@fontsource-variable/inter";
import "./style.css";

function Auth({
  enter,
  signup,
  switchMode,
}: {
  enter: (u: User) => void;
  signup: boolean;
  switchMode: () => void;
}) {
  const { submit, pending, warning } = useSubmit();
  return (
    <main className="auth">
      <section>
        <Brand />
        <h1>{signup ? "Создать аккаунт" : "Войти в Ритм"}</h1>
        <p>
          {signup
            ? "Создавайте проекты и работайте вместе."
            : "Ваши проекты, задачи и обсуждения команды."}
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const values = Object.fromEntries(new FormData(e.currentTarget));
            submit(async () =>
              enter(
                await api<User>(
                  signup ? "/register" : "/login",
                  "POST",
                  values,
                ),
              ),
            );
          }}
        >
          {signup && (
            <label>
              Имя и фамилия
              <input
                required
                name="name"
                autoComplete="name"
                maxLength={64}
                placeholder="Дмитрий Яблоновский"
              />
            </label>
          )}
          <label>
            Электронная почта
            <input
              type="email"
              name="email"
              required
              autoComplete="email"
              placeholder="name@example.com"
            />
          </label>
          <label>
            Пароль
            <input
              type="password"
              name="password"
              required
              minLength={8}
              maxLength={128}
              autoComplete={signup ? "new-password" : "current-password"}
              placeholder="Не менее 8 символов"
            />
          </label>
          {warning}
          <button className="primary" disabled={pending}>
            {signup ? "Зарегистрироваться" : "Войти"}
            <ArrowRight />
          </button>
        </form>
        <footer>
          {signup ? "Есть аккаунт?" : "Нет аккаунта?"}
          <button className="link" onClick={switchMode}>
            {signup ? "Войти" : "Зарегистрироваться"}
          </button>
        </footer>
      </section>
    </main>
  );
}

function App() {
  const [user, setUser] = useState<User | null>();
  const [signup, setSignup] = useState(false);
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    const end = () => {
      setSignup(false);
      setUser(null);
    };
    window.addEventListener("session-end", end);
    api<User>("/me")
      .then(setUser)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) end();
        else setOffline(true);
      });
    return () => window.removeEventListener("session-end", end);
  }, []);
  if (offline)
    return (
      <main className="auth">
        <section>
          <Brand />
          <p>Сервер недоступен.</p>
          <button className="primary" onClick={() => location.reload()}>
            Повторить
          </button>
        </section>
      </main>
    );
  if (user === undefined)
    return (
      <main className="auth">
        <Brand />
      </main>
    );
  if (!user)
    return (
      <Auth
        key={String(signup)}
        enter={setUser}
        signup={signup}
        switchMode={() => setSignup(!signup)}
      />
    );
  return (
    <Workspace
      user={user}
      end={() => {
        setSignup(false);
        setUser(null);
      }}
    />
  );
}
createRoot(document.getElementById("root")!).render(<App />);

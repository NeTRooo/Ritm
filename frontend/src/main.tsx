import { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { ArrowRight } from "lucide-react";
import { api, ApiError, type User } from "./api";
import { Brand, useSubmit } from "./shared";
import Workspace from "./Workspace";
import "@fontsource-variable/inter";
import "./style.css";

type Options = { ldap: boolean; registration: boolean };

function Auth({
  options,
  enter,
  signup,
  switchMode,
}: {
  options: Options;
  enter: (u: User) => void;
  signup: boolean;
  switchMode: () => void;
}) {
  const [ldap, setLdap] = useState(false);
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
        {!signup && options.ldap && (
          <div className="auth-method" role="group" aria-label="Способ входа">
            <button
              disabled={pending}
              aria-pressed={!ldap}
              onClick={() => setLdap(false)}
            >
              Локальный
            </button>
            <button
              disabled={pending}
              aria-pressed={ldap}
              onClick={() => setLdap(true)}
            >
              LDAP
            </button>
          </div>
        )}
        <form
          key={String(ldap)}
          onSubmit={(e) => {
            e.preventDefault();
            const values = Object.fromEntries(new FormData(e.currentTarget));
            submit(async () =>
              enter(
                await api<User>(
                  signup ? "/register" : ldap ? "/login/ldap" : "/login",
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
            {ldap ? "Логин в каталоге" : "Электронная почта"}
            <input
              type={ldap ? "text" : "email"}
              name={ldap ? "login" : "email"}
              required
              autoComplete={ldap ? "username" : "email"}
              placeholder={
                ldap ? "Логин или корпоративная почта" : "name@example.com"
              }
            />
          </label>
          <label>
            Пароль
            <input
              type="password"
              name="password"
              required
              minLength={ldap ? 1 : 8}
              maxLength={ldap ? 512 : 128}
              autoComplete={signup ? "new-password" : "current-password"}
              placeholder={ldap ? "Пароль каталога" : "Не менее 8 символов"}
            />
          </label>
          {warning}
          <button className="primary" disabled={pending}>
            {signup
              ? "Зарегистрироваться"
              : ldap
                ? "Войти через LDAP"
                : "Войти"}
            <ArrowRight />
          </button>
        </form>
        {options.registration && !ldap && (
          <footer>
            {signup ? "Есть аккаунт?" : "Нет аккаунта?"}
            <button className="link" onClick={switchMode}>
              {signup ? "Войти" : "Зарегистрироваться"}
            </button>
          </footer>
        )}
      </section>
    </main>
  );
}

function App() {
  const [user, setUser] = useState<User | null>();
  const [signup, setSignup] = useState(false);
  const [options, setOptions] = useState<Options>();
  const [offline, setOffline] = useState(false);
  useEffect(() => {
    const end = () => {
      setSignup(false);
      setUser(null);
    };
    window.addEventListener("session-end", end);
    api<Options>("/auth/options")
      .then(setOptions)
      .catch(() => setOffline(true));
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
  if (user === undefined || !options)
    return (
      <main className="auth">
        <Brand />
      </main>
    );
  if (!user)
    return (
      <Auth
        key={String(signup)}
        options={options}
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

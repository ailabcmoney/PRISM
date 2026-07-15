import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login } from "../../auth/auth";
import styles from "./LoginPage.module.css";

export function LoginPage() {
  const navigate = useNavigate();
  const [account, setAccount] = useState("");
  const [password, setPassword] = useState("");

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    // Fake auth: no validation — any input logs in.
    login();
    navigate("/", { replace: true });
  }

  return (
    <div className={styles.page}>
      <form className={styles.card} onSubmit={onSubmit}>
        <div className={styles.brand}>PRISM 後台管理</div>
        <label className={styles.field}>
          <span>帳號</span>
          <input className={styles.input} value={account} onChange={(e) => setAccount(e.target.value)} placeholder="輸入帳號" />
        </label>
        <label className={styles.field}>
          <span>密碼</span>
          <input className={styles.input} type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="輸入密碼" />
        </label>
        <button type="submit" className={styles.submit}>登入</button>
        <div className={styles.hint}>示範環境：任意帳號密碼皆可登入</div>
      </form>
    </div>
  );
}

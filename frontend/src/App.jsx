import { BrowserRouter, Route, Routes } from "react-router-dom";
import styles from "./styles/App.module.css";
import HomePage from "./pages/HomePage";

function App() {
  return (
    <div className={styles.container}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<HomePage />} />
        </Routes>
      </BrowserRouter>
    </div>
  );
}

export default App;

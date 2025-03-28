import { useState, useEffect } from "react";
import styles from "../styles/HomePage.module.css";
import GridDisplay from "../components/GridDisplay";

function HomePage() {
  const [awaitingScan, setAwaitingScan] = useState(true);
  const [processing, setProcessing] = useState(false);
  const [boxCode, setBoxCode] = useState(null);
  const [qrCodes, setQrCodes] = useState({});

  useEffect(() => {
    // Create WebSocket connection to the backend
    const socket = new WebSocket("ws://localhost:8000/ws");

    // Handle incoming WebSocket messages
    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);

      // If the message indicates processing, show the message
      if (data.processing) {
        setProcessing(true);
        setBoxCode(null);
        setQrCodes({});
        setAwaitingScan(false); // Stop showing the "Awaiting Scan" message
      } else {
        setProcessing(false); // Hide processing message when data is received

        // Update box code and qr codes with the received data
        if (data.box_code) {
          setBoxCode(data.box_code);
        }

        if (data.qr_codes) {
          setQrCodes(data.qr_codes);
        }
      }
    };

    // Cleanup WebSocket connection on component unmount
    return () => {
      socket.close();
    };
  }, []);

  return (
    <main className={styles.home}>
      <h1>Jensen Lab Rack Reader</h1>

      {awaitingScan && !processing && (
        <p className={styles.processingMessage}>Awaiting Scan...</p> // Show this initially
      )}

      {processing && (
        <p className={styles.processingMessage}>Scan Complete! Processing...</p>
      )}

      {!awaitingScan && !processing && (
        <p>
          <u>Box Code:</u> {boxCode ? boxCode : "NOT FOUND: PLEASE SCAN AGAIN"}
        </p>
      )}

      {/* {add boxCode && } */}
      {Object.keys(qrCodes).length > 0 &&(
        <GridDisplay qrCodeMapping={qrCodes} />
      )}

      {boxCode && qrCodes && (
        <button className={styles.uploadBtn}>Upload Data</button>
      )}

      {/* add download csv button */}
    </main>
  );
}

export default HomePage;

import styles from "../styles/GridDisplay.module.css";

function GridDisplay({ qrCodeMapping }) {
  const numRows = 8; // 8 rows (A-H)
  const numCols = 12; // 12 columns (1-12)

  // Generate grid based on qrCodeMapping
  const grid = [];
  for (let row = 0; row < numRows; row++) {
    const rowData = [];
    for (let col = 1; col <= numCols; col++) {
      const wellId = `${String.fromCharCode(65 + row)}${col}`; // A1, A2, ..., H12
      rowData.push(qrCodeMapping[wellId] || ""); // Use the mapping or empty string if no data
    }
    grid.push(rowData);
  }

  // Render the grid
  return (
    <div className={styles.gridContainer}>
      {/* Header row with numbers 1-12 */}
      <div className={styles.headerRow}>
        <div className={styles.emptyCell}></div>
        {Array.from({ length: numCols }, (_, i) => (
          <div className={styles.topHeaderCell} key={i + 1}>
            {i + 1}
          </div>
        ))}
      </div>

      {/* Grid rows with letters A-H on the left */}
      {grid.map((row, rowIndex) => (
        <div className={styles.row} key={rowIndex}>
          <div className={styles.leftHeaderCell}>
            {String.fromCharCode(65 + rowIndex)}
          </div>{" "}
          {row.map((data, colIndex) => {
            const wellId = `${String.fromCharCode(65 + rowIndex)}${
              colIndex + 1
            }`;
            return (
              <div
                key={wellId}
                className={`${styles.well} ${data === "" ? styles.failed : ""}`}
              >
                {data ? (
                  <span className={styles.qrText}>{data}</span> // Display text here
                ) : (
                  <span className={styles.empty}></span>
                )}
              </div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

export default GridDisplay;

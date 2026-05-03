import "@livekit/components-styles";

export const metadata = { title: "AI Interview Agent" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ margin: 0, fontFamily: "system-ui, sans-serif", background: "#0b0b0f", color: "#fff" }}>
        {children}
      </body>
    </html>
  );
}

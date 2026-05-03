import "./globals.css";

export const metadata = {
  title: "VoicePipe Dashboard",
  description: "Voice agent pipeline analytics and management",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

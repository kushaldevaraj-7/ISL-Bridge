import { Compass } from "lucide-react";
import { BrowserRouter, Link, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { EmptyState } from "./components/ui";
import { SystemProvider } from "./hooks/useSystem";
import { About } from "./pages/About";
import { Dashboard } from "./pages/Dashboard";
import { HistoryPage } from "./pages/HistoryPage";
import { LiveRecognition } from "./pages/LiveRecognition";
import { Performance } from "./pages/Performance";
import { SpeechToSign } from "./pages/SpeechToSign";
import { TextToSpeech } from "./pages/TextToSpeech";

function NotFound() {
  return (
    <div className="center-page">
      <EmptyState
        icon={Compass}
        title="Page not found"
        action={
          <Link className="btn btn-primary" to="/">
            Return to dashboard
          </Link>
        }
      >
        The address does not match a page in ISL Bridge.
      </EmptyState>
    </div>
  );
}

export function App() {
  return (
    <SystemProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="live" element={<LiveRecognition />} />
            <Route path="speech-to-sign" element={<SpeechToSign />} />
            <Route path="text-to-speech" element={<TextToSpeech />} />
            <Route path="history" element={<HistoryPage />} />
            <Route path="performance" element={<Performance />} />
            <Route path="about" element={<About />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </SystemProvider>
  );
}

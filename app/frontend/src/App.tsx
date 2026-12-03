/** Router + providers root. */

import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/layout/AppShell";
import { ApprovalProvider } from "./state/ApprovalContext";
import { ThemeProvider } from "./state/ThemeContext";
import { ToastProvider } from "./components/ui";

import AutonomyScreen from "./screens/AutonomyScreen";
import ChatScreen from "./screens/ChatScreen";
import DocumentsScreen from "./screens/DocumentsScreen";
import FilesScreen from "./screens/FilesScreen";
import GalleryScreen from "./screens/GalleryScreen";
import ImageStudioScreen from "./screens/ImageStudioScreen";
import LogsScreen from "./screens/LogsScreen";
import MediaStudioScreen from "./screens/MediaStudioScreen";
import ProjectsScreen from "./screens/ProjectsScreen";
import ProvidersScreen from "./screens/ProvidersScreen";
import SettingsScreen from "./screens/SettingsScreen";
import SkillsScreen from "./screens/SkillsScreen";
import TasksScreen from "./screens/TasksScreen";

export default function App() {
  return (
    <ThemeProvider>
      <ToastProvider>
        <ApprovalProvider>
          <Routes>
            <Route element={<AppShell />}>
              <Route index element={<Navigate to="/chat" replace />} />
              <Route path="/chat" element={<ChatScreen />} />
              <Route path="/tasks" element={<TasksScreen />} />
              <Route path="/projects" element={<ProjectsScreen />} />
              <Route path="/files" element={<FilesScreen />} />
              <Route path="/media" element={<MediaStudioScreen />} />
              <Route path="/images" element={<ImageStudioScreen />} />
              <Route path="/documents" element={<DocumentsScreen />} />
              <Route path="/autonomy" element={<AutonomyScreen />} />
              <Route path="/gallery" element={<GalleryScreen />} />
              <Route path="/skills" element={<SkillsScreen />} />
              <Route path="/providers" element={<ProvidersScreen />} />
              <Route path="/logs" element={<LogsScreen />} />
              <Route path="/settings" element={<SettingsScreen />} />
              <Route path="*" element={<Navigate to="/chat" replace />} />
            </Route>
          </Routes>
        </ApprovalProvider>
      </ToastProvider>
    </ThemeProvider>
  );
}

/**
 * Output Gallery — browse generated artifacts (images, videos, documents,
 * audio, presentations and code) from the workspace output folders.
 */

import { useEffect, useState } from "react";

import {
  Badge,
  Button,
  Card,
  EmptyState,
  Modal,
  Spinner,
  useAsync,
  useToast,
} from "../components/ui";
import { fileUrl, nexus } from "../lib/api";
import type { FileEntry, FileText } from "../lib/types";

const FOLDERS = [
  "outputs/images",
  "outputs/videos",
  "outputs/documents",
  "outputs/audio",
  "outputs/presentations",
  "outputs/code",
];

const IMAGE_EXT = /\.(png|jpe?g|gif|webp|bmp|svg)$/i;

function isImage(name: string): boolean {
  return IMAGE_EXT.test(name);
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 KB";
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function fileIcon(name: string): string {
  const ext = name.toLowerCase().split(".").pop() ?? "";
  if (["mp4", "mov", "webm", "mkv", "avi"].includes(ext)) return "🎬";
  if (["mp3", "wav", "ogg", "m4a", "flac"].includes(ext)) return "🎵";
  if (["pptx", "ppt", "key"].includes(ext)) return "📊";
  if (["json", "csv", "xml", "yaml", "yml"].includes(ext)) return "🧾";
  if (["md", "txt", "pdf", "docx", "doc", "rtf"].includes(ext)) return "📄";
  if (["py", "ts", "tsx", "js", "jsx", "css", "html", "c", "cpp", "go", "rs", "java"].includes(ext)) {
    return "💻";
  }
  return "📦";
}

export default function GalleryScreen() {
  const { notify } = useToast();
  const [folder, setFolder] = useState(FOLDERS[0]);

  const list = useAsync(() => nexus.files.list(folder), [folder]);
  const entries = list.data?.entries ?? [];

  const [selected, setSelected] = useState<FileEntry | null>(null);
  const [text, setText] = useState<FileText | null>(null);
  const [readError, setReadError] = useState<string | null>(null);
  const [readLoading, setReadLoading] = useState(false);

  useEffect(() => {
    if (!selected) return;
    let cancelled = false;
    setText(null);
    setReadError(null);
    setReadLoading(true);
    nexus.files
      .read(selected.path)
      .then((result) => {
        if (!cancelled) setText(result);
      })
      .catch((err: unknown) => {
        if (!cancelled) setReadError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setReadLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selected]);

  const refresh = () => {
    list.reload();
    notify("Gallery refreshed", "info");
  };

  return (
    <div className="screen">
      <div className="row-between">
        <div className="stack" style={{ gap: 2 }}>
          <span className="section-title">Output Gallery</span>
          <span className="small muted">Browse generated images, videos, documents and more.</span>
        </div>
        <div className="row">
          <Badge tone="info">{entries.length} files</Badge>
          <Button variant="ghost" size="sm" onClick={refresh}>
            Refresh
          </Button>
        </div>
      </div>

      <div className="row wrap" style={{ gap: 8 }}>
        {FOLDERS.map((option) => (
          <Button
            key={option}
            size="sm"
            variant={option === folder ? "primary" : "default"}
            onClick={() => setFolder(option)}
          >
            {option.split("/").pop()}
          </Button>
        ))}
      </div>

      {list.loading ? (
        <div className="center" style={{ padding: 40 }}>
          <Spinner large />
        </div>
      ) : list.error ? (
        <div className="small" style={{ color: "var(--danger)" }}>
          {list.error}
        </div>
      ) : entries.length === 0 ? (
        <EmptyState title="No files here" hint={`Nothing found in ${folder}.`} />
      ) : (
        <div className="grid grid--4">
          {entries.map((entry) => {
            const image = !entry.is_dir && isImage(entry.name);
            const clickable = !entry.is_dir && !image;
            return (
              <div
                key={entry.path}
                onClick={clickable ? () => setSelected(entry) : undefined}
                style={{ cursor: clickable ? "pointer" : "default" }}
              >
                <Card>
                  {image ? (
                    <img
                      src={fileUrl(entry.path)}
                      alt={entry.name}
                      style={{ width: "100%", height: 140, objectFit: "cover", borderRadius: 10 }}
                    />
                  ) : (
                    <div className="center" style={{ height: 140, fontSize: 40 }}>
                      {entry.is_dir ? "📁" : fileIcon(entry.name)}
                    </div>
                  )}
                  <div className="stack" style={{ gap: 2, marginTop: 10 }}>
                    <span className="truncate" title={entry.name}>
                      {entry.name}
                    </span>
                    <span className="xs muted">{entry.is_dir ? "folder" : formatBytes(entry.size)}</span>
                  </div>
                </Card>
              </div>
            );
          })}
        </div>
      )}

      {selected ? (
        <Modal title={selected.name} onClose={() => setSelected(null)} width={720}>
          {readLoading ? (
            <div className="center" style={{ padding: 24 }}>
              <Spinner large />
            </div>
          ) : text !== null ? (
            <div className="stack" style={{ gap: 8 }}>
              <pre className="json">{text.text}</pre>
              {text.truncated ? (
                <div className="xs muted">Showing the first {text.bytes} bytes.</div>
              ) : null}
            </div>
          ) : (
            <div className="stack" style={{ gap: 8 }}>
              <div className="small muted">
                Preview unavailable{readError ? `: ${readError}` : "."}
              </div>
              <a href={fileUrl(selected.path)} target="_blank" rel="noreferrer">
                Download
              </a>
            </div>
          )}
        </Modal>
      ) : null}
    </div>
  );
}

/**
 * Files screen: browse the workspace, preview images / text and run file tools.
 */

import { useState } from "react";

import {
  Badge,
  Button,
  Card,
  EmptyState,
  Modal,
  Spinner,
  useAsync,
} from "../components/ui";
import { ToolRunner } from "../components/ToolRunner";
import { fileUrl, nexus } from "../lib/api";
import type { FileEntry, FileText } from "../lib/types";

const IMAGE_EXTENSIONS = ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg"];

function isImage(name: string): boolean {
  const dot = name.lastIndexOf(".");
  if (dot === -1) return false;
  return IMAGE_EXTENSIONS.includes(name.slice(dot + 1).toLowerCase());
}

function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return unit === 0 ? `${value} ${units[unit]}` : `${value.toFixed(1)} ${units[unit]}`;
}

function formatModified(seconds: number): string {
  if (!seconds) return "—";
  return new Date(seconds * 1000).toLocaleString();
}

export default function FilesScreen() {
  const [path, setPath] = useState(".");
  const listing = useAsync(() => nexus.files.list(path), [path]);
  const entries = listing.data?.entries ?? [];

  const [preview, setPreview] = useState<FileEntry | null>(null);
  const [previewData, setPreviewData] = useState<FileText | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);

  const openEntry = async (entry: FileEntry) => {
    if (entry.is_dir) {
      setPath(entry.path);
      return;
    }
    setPreview(entry);
    setPreviewData(null);
    setPreviewError(null);
    if (isImage(entry.name)) return;
    setPreviewLoading(true);
    try {
      setPreviewData(await nexus.files.read(entry.path));
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : String(err));
    } finally {
      setPreviewLoading(false);
    }
  };

  const goUp = () => {
    const parent = listing.data?.parent;
    if (parent) setPath(parent);
  };

  return (
    <div className="screen">
      <Card
        title="Files"
        subtitle={listing.data?.path ?? path}
        actions={
          <div className="row">
            <Button size="sm" variant="ghost" onClick={goUp} disabled={!listing.data?.parent}>
              ↑ Up
            </Button>
            <Button size="sm" variant="ghost" onClick={listing.reload}>
              Reload
            </Button>
          </div>
        }
      >
        <div className="row wrap" style={{ gap: 6, marginBottom: 12 }}>
          <Badge tone="info">{listing.data?.path ?? path}</Badge>
          <span className="xs muted">{entries.length} entries</span>
        </div>

        {listing.loading ? (
          <div className="center" style={{ padding: 40 }}>
            <Spinner large />
          </div>
        ) : listing.error ? (
          <div className="small" style={{ color: "var(--danger)" }}>
            {listing.error}
          </div>
        ) : entries.length ? (
          <div className="scroll">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th style={{ width: 120 }}>Size</th>
                  <th style={{ width: 200 }}>Modified</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry) => (
                  <tr
                    key={entry.path}
                    onClick={() => void openEntry(entry)}
                    style={{ cursor: "pointer" }}
                  >
                    <td>
                      {entry.is_dir ? "📁" : "📄"} {entry.name}
                    </td>
                    <td>{entry.is_dir ? "—" : formatBytes(entry.size)}</td>
                    <td>{entry.is_dir ? "—" : formatModified(entry.modified)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <EmptyState icon="📂" title="Empty folder" hint="This directory has no entries." />
        )}
      </Card>

      <ToolRunner category="filesystem" title="File tools" />

      {preview ? (
        <Modal
          title={preview.name}
          onClose={() => setPreview(null)}
          width={760}
          footer={
            <a className="btn" href={fileUrl(preview.path)} target="_blank" rel="noreferrer">
              Download
            </a>
          }
        >
          {isImage(preview.name) ? (
            <img src={fileUrl(preview.path)} alt={preview.name} style={{ maxWidth: "100%" }} />
          ) : previewLoading ? (
            <div className="row muted small">
              <Spinner /> Loading…
            </div>
          ) : previewError ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {previewError}
            </div>
          ) : (
            <div className="stack" style={{ gap: 8 }}>
              <pre className="json">{previewData?.text ?? ""}</pre>
              {previewData?.truncated ? (
                <div className="xs muted">Preview truncated (read {previewData.bytes} bytes).</div>
              ) : null}
            </div>
          )}
        </Modal>
      ) : null}
    </div>
  );
}

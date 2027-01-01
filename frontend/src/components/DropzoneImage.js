import React, { useCallback, useState } from 'react';
import { useDropzone } from 'react-dropzone';
import { UploadCloud, FileCheck, AlertCircle, X, FileText } from 'lucide-react';

export default function DropzoneImage({
  file,
  onFileSelect,
  onFileRemove,
  error,
  label = "Upload Doctor's Fitness Clearance Letter",
  maxSizeMB = 2,
}) {
  const [preview, setPreview] = useState(null);

  const onDrop = useCallback(
    (acceptedFiles) => {
      if (acceptedFiles && acceptedFiles.length > 0) {
        const selectedFile = acceptedFiles[0];
        onFileSelect(selectedFile);

        if (selectedFile.type.startsWith('image/')) {
          const objectUrl = URL.createObjectURL(selectedFile);
          setPreview(objectUrl);
        } else {
          setPreview(null);
        }
      }
    },
    [onFileSelect]
  );

  const { getRootProps, getInputProps, isDragActive, fileRejections } = useDropzone({
    onDrop,
    accept: {
      'image/jpeg': ['.jpeg', '.jpg'],
      'image/png': ['.png'],
      'application/pdf': ['.pdf'],
    },
    maxSize: maxSizeMB * 1024 * 1024,
    multiple: false,
  });

  const handleRemove = (e) => {
    e.stopPropagation();
    if (preview) URL.revokeObjectURL(preview);
    setPreview(null);
    if (onFileRemove) onFileRemove();
  };

  const isPDF = file && file.name?.toLowerCase().endsWith('.pdf');

  return (
    <div className="w-full">
      <label className="block text-sm font-semibold text-slate-700 mb-1.5">
        {label} <span className="text-rose-500">*</span>
      </label>
      <p className="text-xs text-slate-500 mb-3">
        Upload the completed, signed, and stamped medical fitness certificate issued by a registered medical practitioner
        (Max {maxSizeMB} MiB, JPEG/PNG/PDF). Scan or photograph the fully filled document clearly.
      </p>

      {!file ? (
        <div
          {...getRootProps()}
          className={`border-2 border-dashed rounded-2xl p-6 text-center cursor-pointer transition-all duration-200 ${
            isDragActive
              ? 'border-blue-500 bg-blue-50/60 ring-2 ring-blue-500/20'
              : error
              ? 'border-rose-400 bg-rose-50/30 hover:bg-rose-50/50'
              : 'border-slate-300 hover:border-blue-400 hover:bg-slate-50/70'
          }`}
        >
          <input {...getInputProps()} />
          <div className="flex flex-col items-center justify-center gap-2">
            <div className="w-12 h-12 rounded-full bg-blue-50 flex items-center justify-center text-blue-600 mb-1">
              <UploadCloud className="w-6 h-6" />
            </div>
            <p className="text-sm font-medium text-slate-700">
              <span className="text-blue-600 hover:underline">Click to browse</span> or drag and drop file here
            </p>
            <p className="text-xs text-slate-400">Supported formats: JPEG, PNG, or PDF up to {maxSizeMB} MiB</p>
          </div>
        </div>
      ) : (
        <div className="border border-slate-200 bg-slate-50/70 rounded-2xl p-4 flex items-center justify-between">
          <div className="flex items-center gap-3.5">
            {preview ? (
              <img
                src={preview}
                alt="Clearance Letter Preview"
                className="w-14 h-14 object-cover rounded-xl border border-slate-200 shadow-sm"
              />
            ) : (
              <div className="w-14 h-14 rounded-xl bg-blue-100 text-blue-700 flex items-center justify-center font-bold text-xs uppercase">
                {isPDF ? <FileText className="w-7 h-7" /> : <FileCheck className="w-7 h-7" />}
              </div>
            )}
            <div>
              <p className="text-sm font-semibold text-slate-800 truncate max-w-xs">{file.name}</p>
              <p className="text-xs text-slate-500">
                {(file.size / (1024 * 1024)).toFixed(2)} MiB • {file.type || 'Document'}
              </p>
              <span className="inline-flex items-center text-[11px] font-medium text-emerald-600 mt-0.5">
                <FileCheck className="w-3.5 h-3.5 mr-1" /> Ready for upload
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={handleRemove}
            className="p-1.5 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded-lg transition"
            title="Remove file"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      )}

      {fileRejections && fileRejections.length > 0 && (
        <p className="mt-2 text-xs text-rose-500 flex items-center gap-1 font-medium">
          <AlertCircle className="w-3.5 h-3.5 shrink-0" />
          {fileRejections[0].errors[0]?.message || `File must be under ${maxSizeMB} MiB.`}
        </p>
      )}

      {error && (
        <p className="mt-2 text-xs text-rose-500 flex items-center gap-1 font-medium">
          <AlertCircle className="w-3.5 h-3.5 shrink-0" />
          {error}
        </p>
      )}
    </div>
  );
}

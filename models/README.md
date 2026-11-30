# Modele Locale AI (Kokoro TTS)

Acest director stochează fișierele ONNX pentru sinteza vocală locală (fără costuri de API și cu latență redusă).

## Fișiere Necesare

Pentru ca generarea de voiceover să funcționeze, descarcă următoarele două fișiere în acest folder (`models/`):

1. **`kokoro-v1.0.onnx`** (~325 MB)
2. **`voices-v1.0.bin`** (~28 MB)

## Descărcare Rapidă

Le poți descărca direct de pe pagina oficială de release a proiectului `kokoro-onnx`:
🔗 **[Kokoro-ONNX Releases (v1.0)](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0)**

Sau prin terminal (din rădăcina proiectului):

```bash
# kokoro-v1.0.onnx
curl -L -o models/kokoro-v1.0.onnx https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx

# voices-v1.0.bin
curl -L -o models/voices-v1.0.bin https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin
```

> **Notă:** Aceste fișiere mari sunt ignorate automat în `.gitignore` și nu trebuie comise pe GitHub.

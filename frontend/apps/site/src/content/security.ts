// Copy of the two security pages. One component renders both; only this text changes.
// Every claim comes from docs/wiki/Security.md (and SECURITY.es.md for disclosure): when the wiki
// changes, change it here too. tests/test_site.py compares the commands against the wiki.
const repo = "https://github.com/ZahiriNatZuke/local-delegate";
const advisory = `${repo}/security/advisories/new`;

// The same in both languages, and copied as written in the wiki.
export const verifyCommands = [
  "gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate",
  "gh attestation verify local_delegate_mcp-X.Y.Z-py3-none-any.whl --repo ZahiriNatZuke/local-delegate \\\n  --predicate-type https://cyclonedx.org/bom",
];

interface Outside { title: string; text: string; crosses: string; items?: string[] }
interface Inside { title: string; text: string; sends: string }

export interface SecurityCopy {
  lang: "es" | "en";
  path: string;
  nav: { install: string; figures: string; services: string; servicesPath: string };
  title: string;
  description: string;
  skip: string;
  h1: string;
  lead: string;
  flow: {
    heading: string;
    alt: string;
    outside: string;
    inside: string;
    client: Inside;
    mcp: Inside;
    backend: Inside;
    log: Inside;
    provider: Outside;
    remote: Outside;
    others: Outside;
    legend: string;
  };
  remote: { heading: string; items: string[] };
  stored: { heading: string; items: string[] };
  verify: {
    heading: string;
    intro: string;
    download: string;
    provenance: string;
    sbom: string;
    proves: string;
    releases: string;
  };
  copy: { button: string; copied: string; selected: string; done: string; failed: string };
  report: { heading: string; how: string; include: string; expect: string; cta: string; policy: string; policyUrl: string; advisory: string };
  wiki: { label: string; url: string };
}

/** One URL per language: the switch in the bar is made of links. */
export const languages = [
  { lang: "es", path: "seguridad.html", name: "Español" },
  { lang: "en", path: "security.html", name: "English" },
] as const;

export const es: SecurityCopy = {
  lang: "es",
  path: "seguridad.html",
  nav: { install: "Instalar", figures: "Cifras", services: "Servicios", servicesPath: "servicios.html" },
  title: "Seguridad — local-delegate",
  description: "Qué datos salen de tu máquina al usar local-delegate, cómo verificar una versión y cómo avisar de un fallo de seguridad.",
  skip: "Saltar al contenido",
  h1: "Seguridad",
  lead: "Qué sale de tu máquina, cómo comprobar lo que instalas y cómo avisar de un fallo.",
  flow: {
    heading: "Qué sale de tu máquina y qué no",
    alt: "Tu cliente llama al MCP local-delegate, que lee el fichero y envía el contenido al backend, local por defecto. La respuesta vuelve al cliente y entra en la conversación, que recibe el proveedor del modelo de tu cliente. Si configuras un backend remoto, el contenido delegado viaja hasta él. Algunas órdenes y el panel web contactan PyPI, GitHub, Hugging Face o el proveedor que elijas.",
    outside: "Fuera de tu máquina",
    inside: "En tu máquina",
    client: {
      title: "Tu cliente",
      text: "Claude Code o Codex. Los hooks procesan cada llamada aquí; al backend solo le preguntan si responde, sin contenido.",
      sends: "Pide al MCP con un texto o una ruta →",
    },
    mcp: {
      title: "MCP local-delegate",
      text: "Con una ruta, lee el fichero él mismo: su contenido no pasa por el cliente.",
      sends: "Envía el contenido al backend →",
    },
    backend: {
      title: "Backend local",
      text: "Por defecto, `http://127.0.0.1:9292/v1`. Procesa el contenido.",
      sends: "← La respuesta vuelve al cliente",
    },
    log: {
      title: "Registro y panel",
      text: "Una fila por llamada, sin el texto ni la respuesta. El panel web la lee en 127.0.0.1.",
      sends: "Se queda en disco",
    },
    provider: {
      title: "Proveedor del modelo de tu cliente",
      text: "Recibe tu conversación. La respuesta del modelo delegado entra en ella.",
      crosses: "Sube: la respuesta",
    },
    remote: {
      title: "Backend remoto o API de pago",
      text: "Solo si tú apuntas `LOCAL_DELEGATE_BASE_URL` fuera. El contenido delegado viaja hasta allí.",
      crosses: "Solo si lo configuras: el contenido",
    },
    others: {
      title: "Otras conexiones",
      text: "",
      items: [
        "`doctor` y `update`: pypi.org",
        "`doctor --online`: api.github.com",
        "`setup`: github.com y huggingface.co",
        "`install --provider`: el proveedor que elijas",
      ],
      crosses: "Sale: consultas y descargas",
    },
    legend: "Verde: tu máquina. Azul: fuera. Hojas blancas: el contenido. Hoja amarilla: la respuesta.",
  },
  remote: {
    heading: "Si el backend es remoto",
    items: [
      "Lo que ese servicio haga con el contenido depende de él.",
      "La clave del backend se guarda ligada al host para el que se configuró.",
      "Las peticiones con contenido no usan el proxy del entorno.",
      "A OpenRouter se le pide por defecto no retener ni recolectar datos.",
      "No se obliga a usar HTTPS: usa HTTPS o una red privada.",
      "Si tu cliente usa un daemon de otra máquina, los argumentos viajan a él y los ficheros se leen allí.",
    ],
  },
  stored: {
    heading: "Qué queda guardado",
    items: [
      "Fecha, tool, modelo, tamaños, duración, ruta del fichero, host del backend, máquina y cliente.",
      "No guarda el texto ni la respuesta.",
      "local-delegate no borra estos ficheros por su cuenta.",
      "No encontramos en el código ningún envío de telemetría o analítica al autor del proyecto.",
    ],
  },
  verify: {
    heading: "Cómo verificar una versión",
    intro: "Desde la serie 0.58, cada versión publica un SBOM CycloneDX 1.5 y attestations firmadas sobre el wheel y el sdist. Desde la 0.59 hay otro SBOM con los paquetes con los que se construye el panel web, Chart.js y su tipografía.",
    download: "Descarga el fichero de PyPI y compruébalo con la CLI de GitHub. Cambia X.Y.Z por la versión.",
    provenance: "Procedencia del build",
    sbom: "SBOM de las dependencias de ejecución y del panel web",
    proves: "La attestation demuestra que el fichero salió de ese workflow en este repositorio. No dice que el código esté libre de fallos.",
    releases: "Los SBOM también van adjuntos a cada GitHub Release",
  },
  copy: { button: "Copiar", copied: "Copiado", selected: "Seleccionado", done: "Comando copiado", failed: "No se pudo copiar. El comando quedó seleccionado." },
  report: {
    heading: "Cómo avisar de un fallo",
    how: "Usa el aviso privado de vulnerabilidades de GitHub. No abras un issue público ni un PR con el detalle.",
    include: "Incluye la versión, el sistema operativo, el backend, la configuración sin secretos y los pasos para reproducir.",
    expect: "Acuse en unos días. Lo mantiene una persona en su tiempo libre: no hay SLA ni programa de recompensas. Solo recibe parches la última versión publicada.",
    cta: "Avisar en privado",
    advisory,
    policy: "Política completa",
    policyUrl: `${repo}/blob/main/SECURITY.es.md`,
  },
  wiki: { label: "La página completa en la wiki", url: `${repo}/wiki/Security` },
};

export const en: SecurityCopy = {
  lang: "en",
  path: "security.html",
  nav: { install: "Install", figures: "Figures", services: "Services", servicesPath: "services.html" },
  title: "Security — local-delegate",
  description: "What data leaves your machine when you use local-delegate, how to verify a release and how to report a security flaw.",
  skip: "Skip to content",
  h1: "Security",
  lead: "What leaves your machine, how to check what you install and how to report a flaw.",
  flow: {
    heading: "What leaves your machine and what does not",
    alt: "Your client calls the local-delegate MCP, which reads the file and sends the content to the backend, local by default. The answer goes back to the client and enters the conversation, which your client's model provider receives. If you configure a remote backend, the delegated content travels to it. Some commands and the web panel contact PyPI, GitHub, Hugging Face or the provider you choose.",
    outside: "Outside your machine",
    inside: "On your machine",
    client: {
      title: "Your client",
      text: "Claude Code or Codex. The hooks process each call here; they only ask the backend whether it answers, with no content.",
      sends: "Calls the MCP with a text or a path →",
    },
    mcp: {
      title: "local-delegate MCP",
      text: "Given a path, it reads the file itself: its content does not go through the client.",
      sends: "Sends the content to the backend →",
    },
    backend: {
      title: "Local backend",
      text: "By default, `http://127.0.0.1:9292/v1`. It processes the content.",
      sends: "← The answer goes back to the client",
    },
    log: {
      title: "Log and panel",
      text: "One row per call, without the text or the answer. The web panel reads it on 127.0.0.1.",
      sends: "Stays on disk",
    },
    provider: {
      title: "Your client's model provider",
      text: "It receives your conversation. The delegated model's answer is part of it.",
      crosses: "Goes up: the answer",
    },
    remote: {
      title: "Remote backend or paid API",
      text: "Only if you point `LOCAL_DELEGATE_BASE_URL` outside. The delegated content travels there.",
      crosses: "Only if you set it: the content",
    },
    others: {
      title: "Other connections",
      text: "",
      items: [
        "`doctor` and `update`: pypi.org",
        "`doctor --online`: api.github.com",
        "`setup`: github.com and huggingface.co",
        "`install --provider`: the provider you choose",
      ],
      crosses: "Goes out: checks and downloads",
    },
    legend: "Green: your machine. Blue: outside. White sheets: the content. Yellow sheet: the answer.",
  },
  remote: {
    heading: "If the backend is remote",
    items: [
      "What that service does with the content is up to it.",
      "The backend key is stored bound to the host it was configured for.",
      "Requests that carry content do not use the environment proxy.",
      "OpenRouter is asked by default not to retain or collect data.",
      "HTTPS is not enforced: use HTTPS or a private network.",
      "If your client uses a daemon on another machine, the arguments travel to it and files are read there.",
    ],
  },
  stored: {
    heading: "What is kept",
    items: [
      "Date, tool, model, sizes, duration, file path, backend host, machine and client.",
      "It does not keep the text or the answer.",
      "local-delegate does not delete these files on its own.",
      "We found no telemetry or analytics sent to the project author anywhere in the code.",
    ],
  },
  verify: {
    heading: "How to verify a release",
    intro: "Since the 0.58 series, each release publishes a CycloneDX 1.5 SBOM and signed attestations over the wheel and the sdist. Since 0.59 there is another SBOM with the packages the web panel is built with, Chart.js and its font.",
    download: "Download the file from PyPI and check it with the GitHub CLI. Replace X.Y.Z with the version.",
    provenance: "Build provenance",
    sbom: "SBOM of the runtime dependencies and of the web panel",
    proves: "The attestation proves that the file came out of that workflow in this repository. It does not say the code is free of defects.",
    releases: "The SBOMs are also attached to each GitHub Release",
  },
  copy: { button: "Copy", copied: "Copied", selected: "Selected", done: "Command copied", failed: "Could not copy. The command is selected." },
  report: {
    heading: "How to report a flaw",
    how: "Use GitHub's private vulnerability reporting. Do not open a public issue or a PR with the details.",
    include: "Include the version, operating system, backend, configuration without secrets and steps to reproduce.",
    expect: "An acknowledgement within a few days. One person maintains it in their spare time: there is no SLA and no bounty program. Only the latest published version gets patches.",
    cta: "Report privately",
    advisory,
    policy: "Full policy",
    policyUrl: `${repo}/blob/main/SECURITY.md`,
  },
  wiki: { label: "The full page on the wiki", url: `${repo}/wiki/Security.en` },
};

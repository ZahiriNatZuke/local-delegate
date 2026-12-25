// Copy of the two services pages. One component renders both; only this text changes.
const discussion = "https://github.com/ZahiriNatZuke/local-delegate/discussions/new?category=services";

export interface ServicesCopy {
  lang: "es" | "en";
  path: string;
  other: { lang: "es" | "en"; path: string; label: string };
  title: string;
  description: string;
  skip: string;
  h1: string;
  offerHeading: string;
  offer: string;
  packagesHeading: string;
  package: { name: string; scope: string; price: string; unit: string };
  status: string;
  range: string;
  contactHeading: string;
  contact: string;
  cta: string;
  discussion: string;
}

export const es: ServicesCopy = {
  lang: "es",
  path: "servicios.html",
  other: { lang: "en", path: "services.html", label: "English" },
  title: "Servicios — local-delegate",
  description: "Puesta en marcha de local-delegate con tu backend de modelos: instalación, hooks, reglas de delegación y medición del ahorro.",
  skip: "Saltar al contenido",
  h1: "Servicios",
  offerHeading: "Qué ofrecemos",
  offer: "Integración de herramientas de IA local en tu flujo de trabajo: instalación y configuración de local-delegate con tu backend de modelos, ajuste de hooks y reglas de delegación, y acompañamiento para medir el ahorro en tu propio equipo.",
  packagesHeading: "Paquetes",
  package: {
    name: "Puesta en marcha",
    scope: "Instalación, configuración del backend y de los hooks, prueba en vivo",
    price: "De 1.500 a 5.000 USD según el alcance",
    unit: "Cada círculo son 500 USD.",
  },
  status: "Los precios son una propuesta: el precio final se acuerda con cada cliente.",
  range: "El precio final se fija con cada cliente dentro de ese rango, según el número de equipos y backends.",
  contactHeading: "Contacto",
  contact: "Abre una conversación en GitHub Discussions, categoría «Services». Si prefieres seguir en privado, desde ahí acordamos el canal.",
  cta: "Abrir una conversación",
  discussion,
};

export const en: ServicesCopy = {
  lang: "en",
  path: "services.html",
  other: { lang: "es", path: "servicios.html", label: "Español" },
  title: "Services — local-delegate",
  description: "Getting local-delegate running with your model backend: install, hooks, delegation rules and measuring the savings.",
  skip: "Skip to content",
  h1: "Services",
  offerHeading: "What we offer",
  offer: "Bringing local AI tools into your workflow: installing and configuring local-delegate with your model backend, tuning hooks and delegation rules, and helping you measure the savings on your own team.",
  packagesHeading: "Packages",
  package: {
    name: "Getting started",
    scope: "Install, backend and hook configuration, live check",
    price: "1,500 to 5,000 USD depending on scope",
    unit: "Each circle is 500 USD.",
  },
  status: "Prices are a proposal: the final price is agreed with each client.",
  range: "The final price is agreed with each client within that range, depending on the number of teams and backends.",
  contactHeading: "Contact",
  contact: "Start a conversation in GitHub Discussions, “Services” category. If you prefer to continue privately, we agree on a channel there.",
  cta: "Start a conversation",
  discussion,
};

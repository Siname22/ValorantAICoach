import { Routes } from '@angular/router';

export const demoRoutes: Routes = [
  {
    path: '',
    pathMatch: 'full',
    loadComponent: () =>
      import('./pages/landing-page.component').then((m) => m.LandingPageComponent),
    title: 'SiNaMe AI Coach · Deterministic Post-Match Coaching',
  },
  {
    path: 'demo',
    loadComponent: () =>
      import('./pages/demo-shell.component').then((m) => m.DemoShellComponent),
    children: [
      {
        path: '',
        pathMatch: 'full',
        loadComponent: () =>
          import('./pages/demo-intro.component').then((m) => m.DemoIntroComponent),
        title: 'Synthetic Demo · SiNaMe AI Coach',
      },
      {
        path: 'vinculo',
        loadComponent: () =>
          import('./pages/demo-link.component').then((m) => m.DemoLinkComponent),
        title: 'Planned RSO Opt-In · SiNaMe AI Coach Demo',
      },
      {
        path: 'perfil',
        loadComponent: () =>
          import('./pages/demo-profile.component').then((m) => m.DemoProfileComponent),
        title: 'Synthetic Profiles · SiNaMe AI Coach Demo',
      },
      {
        path: 'partidas',
        loadComponent: () =>
          import('./pages/demo-matches.component').then((m) => m.DemoMatchesComponent),
        title: 'Match History · SiNaMe AI Coach Demo',
      },
      {
        path: 'informes',
        loadComponent: () =>
          import('./pages/demo-reports.component').then((m) => m.DemoReportsComponent),
        title: 'v2 Report & Abstention · SiNaMe AI Coach Demo',
      },
      {
        path: 'progresion',
        loadComponent: () =>
          import('./pages/demo-progression.component').then((m) => m.DemoProgressionComponent),
        title: 'Progression & Limits · SiNaMe AI Coach Demo',
      },
      {
        path: 'final',
        loadComponent: () =>
          import('./pages/demo-final.component').then((m) => m.DemoFinalComponent),
        title: 'Session Reset & Controls · SiNaMe AI Coach Demo',
      },
    ],
  },
  {
    path: 'privacy',
    loadComponent: () =>
      import('./pages/privacy-page.component').then((m) => m.PrivacyPageComponent),
    title: 'Privacy Policy (Draft) · SiNaMe AI Coach',
  },
  {
    path: 'terms',
    loadComponent: () =>
      import('./pages/terms-page.component').then((m) => m.TermsPageComponent),
    title: 'Terms of Service (Draft) · SiNaMe AI Coach',
  },
  {
    path: '**',
    redirectTo: '',
  },
];

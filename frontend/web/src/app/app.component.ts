import { ChangeDetectionStrategy, Component, inject, OnInit, effect, signal } from '@angular/core';
import { LanguageService } from './core/i18n/language.service';
import { Title } from '@angular/platform-browser';
import { Router, RouterOutlet } from '@angular/router';
import { SkipLinkComponent } from './shared/ui/skip-link/skip-link.component';
import { SidebarComponent } from './shared/ui/sidebar/sidebar.component';
import { RouteFocusService } from './core/a11y/route-focus.service';

@Component({
  selector: 'app-root',
  host: {
    '(window:online)': 'offline.set(false)',
    '(window:offline)': 'offline.set(true)',
  },
  standalone: true,
  imports: [RouterOutlet, SkipLinkComponent, SidebarComponent],
  template: `
    <!-- Skip link must be first focusable element for WCAG 2.2 AA -->
    <app-skip-link></app-skip-link>

    <div class="app-layout">
      <!-- Landmark: nav is inside sidebar -->
      <app-sidebar></app-sidebar>

      <div class="workspace">
        <header class="topbar">
          <span class="mode"
            >{{ language.text('Centro de análisis', 'Analysis hub') }} <b>//</b> VALORANT</span
          >
          <div
            class="languages"
            role="group"
            [attr.aria-label]="language.text('Idioma', 'Language')"
          >
            @for (locale of locales; track locale) {
              <button
                type="button"
                [attr.lang]="locale"
                [attr.data-lang]="locale"
                [attr.aria-pressed]="language.lang() === locale"
                [attr.aria-label]="locale === 'es' ? 'ES · Español' : 'EN · English'"
                (click)="language.setLanguage(locale)"
              >
                {{ locale.toUpperCase() }}
              </button>
            }
          </div>
        </header>
        <main id="main-content" class="main-content" tabindex="-1">
          <div role="status">
            @if (offline()) {
              <p>{{ language.text('Sin conexión. Comprueba tu red antes de volver a intentarlo.', 'Offline. Check your connection before trying again.') }}</p>
            }
          </div>
          <router-outlet></router-outlet>
        </main>
        <footer lang="en">
          SiNaMe AI Coach isn't endorsed by Riot Games and doesn't reflect the views or opinions of
          Riot Games or anyone officially involved in producing or managing Riot Games properties.
          Riot Games, and all associated properties are trademarks or registered trademarks of Riot
          Games, Inc.
        </footer>
      </div>
    </div>
  `,
  styles: [
    `
      :host {
        display: block;
        min-height: 100vh;
        background-color: var(--color-bg-page);
        color: var(--color-text);
      }

      .app-layout {
        display: flex;
        min-height: 100vh;
      }

      .workspace {
        min-width: 0;
        flex: 1;
        display: flex;
        flex-direction: column;
        background: radial-gradient(ellipse at 70% 0%, #33205c40, transparent 58%);
      }
      .topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        padding: 10px var(--main-padding);
        border-bottom: 1px solid var(--color-border);
      }
      .mode {
        font: 600 13px var(--font-family-display);
        text-transform: uppercase;
        letter-spacing: 1.75px;
        color: var(--color-text-secondary);
      }
      b {
        color: var(--nt-lime);
        margin: 0 10px;
      }
      .languages {
        display: flex;
        gap: 3px;
      }
      .languages button {
        font: 600 14px var(--font-family-display);
        text-transform: uppercase;
        width: 44px;
        height: 44px;
        border: 1px solid transparent;
        color: #bec6db;
        background: transparent;
        border-radius: 5px;
        cursor: pointer;
      }
      .languages button:hover {
        border-color: var(--color-border-input);
      }
      .languages [aria-pressed='true'] {
        color: var(--nt-lime);
        background: #c6ff3d12;
        border-color: #95b759;
      }
      footer {
        margin-top: auto;
        color: #939eb9;
        font-size: 12px;
        padding: 18px var(--main-padding);
        border-top: 1px solid var(--color-border);
        text-wrap: pretty;
      }
      @media (max-width: 900px) {
        .topbar {
          position: absolute;
          top: 10px;
          right: 13px;
          border: 0;
          padding: 0;
        }
        .mode {
          display: none;
        }
        footer {
          padding: 16px;
        }
      }
      .main-content {
        width: 100%;
        max-width: 1640px;
        margin: 0 auto;
        flex: 1;
        padding: var(--main-padding);
        min-width: 0;
        outline: none;
      }

      @media (max-width: 900px) {
        .app-layout {
          flex-direction: column;
        }
        .main-content {
          padding: 20px 16px;
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AppComponent implements OnInit {
  readonly offline = signal(!navigator.onLine);
  readonly language = inject(LanguageService);
  readonly locales = ['es', 'en'] as const;
  private readonly router = inject(Router);
  private readonly title = inject(Title);

  constructor() {
    effect(() => {
      const current = this.router.lastSuccessfulNavigation();
      const names = this.language.dictionary().nav;
      const pages: Record<string, string> = {
        resumen: names.summary,
        partidas: names.matches,
        informes: names.reports,
        coach: names.coach,
        cuenta: names.account,
        marcador: names.vision,
      };
      const path = current?.finalUrl?.root.children['primary']?.segments[0]?.path;
      if (path && pages[path]) this.title.setTitle(pages[path] + ' · SiNaMe AI Coach');
    });
  }

  private readonly routeFocusService = inject(RouteFocusService);

  ngOnInit(): void {
    this.routeFocusService.init();
  }
}

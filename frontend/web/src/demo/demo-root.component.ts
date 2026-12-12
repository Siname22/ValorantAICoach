import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { RouteFocusService } from '../app/core/a11y/route-focus.service';
import { DemoLangService } from './demo-lang.service';
import { DemoSkipLinkComponent } from './demo-skip-link.component';

@Component({
  selector: 'app-demo-root',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, DemoSkipLinkComponent],
  template: `
    <app-demo-skip-link></app-demo-skip-link>

    <aside
      class="synthetic-aside"
      [attr.aria-label]="i18n.pick('Synthetic demonstration notice', 'Aviso de demostración sintética')"
    >
      <div class="synthetic-strip" data-testid="demo-banner">
        <span class="strip-pill">
          {{ i18n.pick('SYNTHETIC DEMO · FICTIONAL DATA ONLY', 'DEMO SINTÉTICA · DATOS FICTICIOS') }}
        </span>
        <span class="strip-text">
          {{
            i18n.pick(
              'SiNaMe AI Coach static presentation · Zero calls to Riot, HenrikDev, Tracker, or Gemini · RSO pending approval',
              'Presentación estática de SiNaMe AI Coach · Cero llamadas a Riot, HenrikDev, Tracker o Gemini · RSO pendiente de aprobación'
            )
          }}
        </span>
      </div>
    </aside>

    <header class="demo-topbar">
      <div class="topbar-inner">
        <a routerLink="/" class="brand-link" (click)="closeMobileMenu()">
          <img
            src="assets/siname-mark.svg"
            alt=""
            aria-hidden="true"
            width="34"
            height="34"
            class="brand-mark"
          />
          <span class="brand-text">
            <strong>SiNaMe AI Coach</strong>
            <small>{{ i18n.pick('Post-Match Coaching', 'Coaching Post-Partida') }}</small>
          </span>
        </a>

        <nav class="desktop-nav" aria-label="Primary navigation">
          <a
            routerLink="/"
            routerLinkActive="is-active"
            [routerLinkActiveOptions]="{ exact: true }"
            class="nav-link"
          >
            {{ i18n.pick('Overview', 'Inicio') }}
          </a>
          <a routerLink="/demo" routerLinkActive="is-active" class="nav-link">
            {{ i18n.pick('Interactive Demo', 'Demo Interactiva') }}
          </a>
          <a routerLink="/privacy" routerLinkActive="is-active" class="nav-link">
            {{ i18n.pick('Privacy (Draft)', 'Privacidad (Borrador)') }}
          </a>
          <a routerLink="/terms" routerLinkActive="is-active" class="nav-link">
            {{ i18n.pick('Terms (Draft)', 'Condiciones (Borrador)') }}
          </a>
        </nav>

        <div class="topbar-controls">
          <div class="lang-switch" role="group" [attr.aria-label]="i18n.pick('Language', 'Idioma')">
            <button
              type="button"
              class="lang-btn"
              [class.is-selected]="i18n.lang() === 'en'"
              [attr.aria-pressed]="i18n.lang() === 'en'"
              (click)="i18n.setLang('en')"
              data-testid="lang-en"
            >
              EN
            </button>
            <button
              type="button"
              class="lang-btn"
              [class.is-selected]="i18n.lang() === 'es'"
              [attr.aria-pressed]="i18n.lang() === 'es'"
              (click)="i18n.setLang('es')"
              data-testid="lang-es"
            >
              ES
            </button>
          </div>

          <a routerLink="/demo" class="topbar-cta">
            {{ i18n.pick('Launch Demo', 'Abrir Demo') }}
          </a>

          <button
            type="button"
            class="mobile-menu-btn"
            [attr.aria-expanded]="mobileMenuOpen()"
            aria-controls="demo-mobile-nav"
            (click)="toggleMobileMenu()"
            data-testid="mobile-menu-toggle"
          >
            {{ mobileMenuOpen() ? i18n.pick('Close', 'Cerrar') : i18n.pick('Menu', 'Menú') }}
          </button>
        </div>
      </div>

      @if (mobileMenuOpen()) {
        <nav
          id="demo-mobile-nav"
          class="mobile-nav"
          aria-label="Mobile navigation"
          data-testid="mobile-nav"
        >
          <a
            routerLink="/"
            routerLinkActive="is-active"
            [routerLinkActiveOptions]="{ exact: true }"
            class="nav-link"
            (click)="closeMobileMenu()"
          >
            {{ i18n.pick('Overview', 'Inicio') }}
          </a>
          <a
            routerLink="/demo"
            routerLinkActive="is-active"
            class="nav-link"
            (click)="closeMobileMenu()"
          >
            {{ i18n.pick('Interactive Demo', 'Demo Interactiva') }}
          </a>
          <a
            routerLink="/privacy"
            routerLinkActive="is-active"
            class="nav-link"
            (click)="closeMobileMenu()"
          >
            {{ i18n.pick('Privacy (Draft)', 'Privacidad (Borrador)') }}
          </a>
          <a
            routerLink="/terms"
            routerLinkActive="is-active"
            class="nav-link"
            (click)="closeMobileMenu()"
          >
            {{ i18n.pick('Terms (Draft)', 'Condiciones (Borrador)') }}
          </a>
        </nav>
      }
    </header>

    <main id="main-content" class="demo-main" tabindex="-1">
      <router-outlet></router-outlet>
    </main>

    <footer class="demo-footer" data-testid="global-footer">
      <div class="footer-inner">
        <div class="footer-top">
          <div class="footer-brand">
            <strong>SiNaMe AI Coach</strong>
            <span>
              {{
                i18n.pick(
                  'Static Pre-Approval Presentation Build (DEMO-02) · Fictional synthetic data only',
                  'Compilación estática de presentación previa a aprobación (DEMO-02) · Solo datos sintéticos ficticios'
                )
              }}
            </span>
          </div>
          <nav class="footer-links" aria-label="Footer links">
            <a routerLink="/demo" class="footer-link">{{ i18n.pick('Synthetic Demo', 'Demo Sintética') }}</a>
            <a routerLink="/privacy" class="footer-link">{{ i18n.pick('Privacy Policy (Draft)', 'Privacidad (Borrador)') }}</a>
            <a routerLink="/terms" class="footer-link">{{ i18n.pick('Terms of Service (Draft)', 'Condiciones (Borrador)') }}</a>
            <a routerLink="/" fragment="contact" class="footer-link">{{ i18n.pick('Contact', 'Contacto') }}</a>
          </nav>
        </div>
        <p class="riot-disclaimer" data-testid="riot-disclaimer">
          SiNaMe AI Coach isn't endorsed by Riot Games and doesn't reflect the views or opinions of
          Riot Games or anyone officially involved in producing or managing Riot Games properties.
          Riot Games, and all associated properties are trademarks or registered trademarks of Riot
          Games, Inc.
        </p>
      </div>
    </footer>
  `,
  styles: [
    `
      :host {
        display: flex;
        flex-direction: column;
        min-height: 100vh;
        background:
          radial-gradient(circle at 12% 0%, rgba(109, 63, 224, 0.22), transparent 42%),
          radial-gradient(circle at 90% 10%, rgba(198, 255, 61, 0.08), transparent 34%),
          var(--color-bg-page);
        color: var(--color-text-primary);
      }

      .synthetic-strip {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: center;
        gap: 10px;
        padding: 8px 16px;
        background: #2f1961;
        border-bottom: 1px solid #8b5cf6;
        color: #f4efff;
        font-size: 13px;
        text-align: center;
      }

      .strip-pill {
        display: inline-flex;
        align-items: center;
        padding: 2px 10px;
        border-radius: 999px;
        background: var(--color-action-primary);
        color: var(--color-action-text);
        font-family: var(--font-family-display);
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.05em;
      }

      .demo-topbar {
        position: sticky;
        top: 0;
        z-index: 30;
        background: rgba(11, 13, 18, 0.92);
        backdrop-filter: blur(10px);
        border-bottom: 1px solid var(--color-border);
      }

      .topbar-inner {
        max-width: var(--demo-container-max);
        margin: 0 auto;
        padding: 12px 20px;
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
      }

      .brand-link {
        display: inline-flex;
        align-items: center;
        gap: 10px;
        min-width: 0;
      }

      .brand-mark {
        width: 34px;
        height: 34px;
        display: block;
      }

      .brand-text {
        display: grid;
        line-height: 1.15;
      }

      .brand-text strong {
        font-family: var(--font-family-display);
        font-size: 17px;
        color: var(--color-text-primary);
      }

      .brand-text small {
        font-size: 11px;
        color: #c8b8ff;
        letter-spacing: 0.04em;
        text-transform: uppercase;
      }

      .desktop-nav {
        display: flex;
        align-items: center;
        gap: 6px;
      }

      .nav-link {
        display: inline-flex;
        align-items: center;
        padding: 0 12px;
        min-height: var(--min-touch-target);
        border-radius: var(--radius-nav);
        font-size: 14px;
        font-weight: 500;
        color: var(--color-text-secondary);
        border: 1px solid transparent;
        transition:
          background-color var(--transition-fast),
          color var(--transition-fast),
          border-color var(--transition-fast);
      }

      .nav-link:hover {
        color: var(--color-text-primary);
        background: rgba(109, 63, 224, 0.16);
      }

      .nav-link.is-active {
        color: #ffffff;
        background: rgba(109, 63, 224, 0.3);
        border-color: rgba(167, 139, 250, 0.55);
      }

      .topbar-controls {
        display: flex;
        align-items: center;
        gap: 10px;
      }

      .lang-switch {
        display: inline-flex;
        border: 1px solid var(--color-border-input);
        border-radius: var(--radius-nav);
        overflow: hidden;
      }

      .lang-btn {
        min-height: var(--min-touch-target);
        min-width: 44px;
        padding: 0 10px;
        font-family: var(--font-family-display);
        font-size: 12px;
        font-weight: 700;
        color: var(--color-text-secondary);
        background: #121621;
      }

      .lang-btn.is-selected {
        background: var(--demo-violet);
        color: #ffffff;
      }

      .topbar-cta {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        min-height: var(--min-touch-target);
        padding: 0 16px;
        border-radius: var(--radius-control);
        background: var(--color-action-primary);
        color: var(--color-action-text);
        font-family: var(--font-family-display);
        font-size: 13px;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        white-space: nowrap;
      }

      .topbar-cta:hover {
        background: var(--color-action-primary-hover);
      }

      .mobile-menu-btn {
        display: none;
        min-height: var(--min-touch-target);
        padding: 0 14px;
        border-radius: var(--radius-nav);
        border: 1px solid var(--color-border-input);
        background: #151a23;
        color: var(--color-text-primary);
        font-family: var(--font-family-display);
        font-size: 13px;
        font-weight: 700;
        text-transform: uppercase;
      }

      .mobile-nav {
        display: grid;
        gap: 6px;
        padding: 12px 20px 16px;
        border-top: 1px solid var(--color-border);
        background: #0e1119;
      }

      .demo-main {
        flex: 1;
        padding: 28px 20px 48px;
        min-width: 0;
        outline: none;
      }

      .demo-footer {
        border-top: 1px solid var(--color-border);
        background: #0d1017;
        padding: 24px 20px 32px;
      }

      .footer-inner {
        max-width: var(--demo-container-max);
        margin: 0 auto;
        display: grid;
        gap: 16px;
      }

      .footer-top {
        display: flex;
        flex-wrap: wrap;
        justify-content: space-between;
        align-items: center;
        gap: 14px;
      }

      .footer-brand {
        display: grid;
        gap: 4px;
      }

      .footer-brand strong {
        font-family: var(--font-family-display);
        font-size: 16px;
      }

      .footer-brand span {
        font-size: 13px;
        color: var(--color-text-secondary);
      }

      .footer-links {
        display: flex;
        flex-wrap: wrap;
        gap: 12px;
      }

      .footer-link {
        display: inline-flex;
        align-items: center;
        min-height: var(--min-touch-target);
        padding: 0 8px;
        color: #d7ff78;
        font-size: 14px;
        text-decoration: underline;
        text-underline-offset: 3px;
      }

      .riot-disclaimer {
        font-size: 12px;
        line-height: 1.55;
        color: var(--color-text-secondary);
        padding-top: 12px;
        border-top: 1px solid var(--color-border);
      }

      @media (max-width: 900px) {
        .demo-topbar {
          position: static;
        }

        .desktop-nav,
        .topbar-cta {
          display: none;
        }

        .mobile-menu-btn {
          display: inline-flex;
        }
      }

      @media (max-width: 480px) {
        .topbar-inner {
          padding: 10px 12px;
          gap: 8px;
          flex-wrap: wrap;
        }

        .brand-mark {
          width: 26px;
          height: 26px;
        }

        .brand-text strong {
          font-size: 14px;
        }

        .brand-text small {
          display: none;
        }

        .topbar-controls {
          margin-left: auto;
          gap: 6px;
        }

        .lang-btn {
          min-width: 44px;
          padding: 0 6px;
        }

        .mobile-menu-btn {
          padding: 0 10px;
          font-size: 12px;
        }

        .demo-main {
          padding: 18px 12px 32px;
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoRootComponent implements OnInit {
  private readonly routeFocusService = inject(RouteFocusService);
  readonly i18n = inject(DemoLangService);
  readonly mobileMenuOpen = signal(false);

  ngOnInit(): void {
    this.routeFocusService.init();
  }

  toggleMobileMenu(): void {
    this.mobileMenuOpen.update((open) => !open);
  }

  closeMobileMenu(): void {
    this.mobileMenuOpen.set(false);
  }
}

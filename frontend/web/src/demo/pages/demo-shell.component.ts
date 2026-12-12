import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';
import { DemoProfileKey } from '../synthetic-demo-api.service';

@Component({
  selector: 'app-demo-shell',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <div class="demo-page" data-testid="demo-shell">
      <section class="demo-toolbar" aria-label="Interactive demo controls">
        <div class="toolbar-meta">
          <span class="demo-badge demo-badge--violet">
            {{ i18n.pick('7-Step Guided Walkthrough', 'Recorrido Guiado de 7 Pasos') }}
          </span>
          <p class="demo-muted">
            {{
              i18n.pick(
                'Active fictional profile:',
                'Perfil ficticio activo:'
              )
            }}
            <strong data-testid="active-profile-label">
              {{ state.activeMeta().gameName }}#{{ state.activeMeta().tagLine }} ({{ state.activeMeta().regionLabel }})
            </strong>
          </p>
        </div>

        <div class="toolbar-controls">
          <div class="profile-picker">
            <label for="demo-shell-profile" class="picker-label">
              {{ i18n.pick('Synthetic profile', 'Perfil sintético') }}
            </label>
            <select
              id="demo-shell-profile"
              [value]="state.activeKey()"
              (change)="onSelectProfile($any($event.target).value)"
              data-testid="shell-profile-select"
            >
              <option value="a">DemoAgent#DEMO1 · EU (5 Competitive)</option>
              <option value="b">DemoRookie#DEMO2 · NA (0 Matches)</option>
            </select>
          </div>

          <button
            type="button"
            class="demo-btn demo-btn--ghost"
            (click)="onReset()"
            data-testid="shell-reset-btn"
          >
            {{ i18n.pick('Reset demo', 'Restablecer demo') }}
          </button>
        </div>
      </section>

      <nav class="step-rail" [attr.aria-label]="i18n.pick('Demo walkthrough steps', 'Pasos de la demostración')">
        <a
          routerLink="/demo"
          routerLinkActive="is-current"
          [routerLinkActiveOptions]="{ exact: true }"
          class="step-link"
        >
          1. {{ i18n.pick('Start', 'Inicio') }}
        </a>
        <a routerLink="/demo/vinculo" routerLinkActive="is-current" class="step-link">
          2. {{ i18n.pick('Future RSO', 'Vínculo RSO') }}
        </a>
        <a routerLink="/demo/perfil" routerLinkActive="is-current" class="step-link">
          3. {{ i18n.pick('Profile', 'Perfil') }}
        </a>
        <a routerLink="/demo/partidas" routerLinkActive="is-current" class="step-link">
          4. {{ i18n.pick('Matches', 'Partidas') }}
        </a>
        <a routerLink="/demo/informes" routerLinkActive="is-current" class="step-link">
          5. {{ i18n.pick('v2 Report', 'Informe v2') }}
        </a>
        <a routerLink="/demo/progresion" routerLinkActive="is-current" class="step-link">
          6. {{ i18n.pick('Progression', 'Progresión') }}
        </a>
        <a routerLink="/demo/final" routerLinkActive="is-current" class="step-link">
          7. {{ i18n.pick('Finish & Reset', 'Final y Reinicio') }}
        </a>
      </nav>

      <router-outlet></router-outlet>
    </div>
  `,
  styles: [
    `
      .demo-toolbar {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 14px;
        padding: 16px 20px;
        border-radius: var(--radius-card);
        border: 1px solid var(--demo-border-glow);
        background: var(--color-bg-card);
      }

      .toolbar-meta {
        display: grid;
        gap: 6px;
      }

      .toolbar-meta strong {
        color: var(--color-text-primary);
      }

      .toolbar-controls {
        display: flex;
        flex-wrap: wrap;
        align-items: end;
        gap: 12px;
      }

      .profile-picker {
        display: grid;
        gap: 4px;
      }

      .picker-label {
        font-size: 12px;
        color: var(--color-text-secondary);
      }

      .profile-picker select {
        min-height: var(--min-touch-target);
        padding: 0 12px;
        border-radius: var(--radius-control);
        border: 1px solid var(--color-border-input);
        background: #0d1018;
        color: var(--color-text-primary);
      }

      .step-rail {
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
      }

      .step-link {
        display: inline-flex;
        align-items: center;
        min-height: var(--min-touch-target);
        padding: 0 14px;
        border-radius: var(--radius-nav);
        border: 1px solid var(--color-border);
        background: #121621;
        color: var(--color-text-secondary);
        font-size: 14px;
        font-weight: 500;
      }

      .step-link:hover {
        color: var(--color-text-primary);
        border-color: var(--demo-violet-bright);
      }

      .step-link.is-current {
        background: var(--demo-violet);
        border-color: var(--demo-violet-bright);
        color: #ffffff;
        font-weight: 700;
      }

      @media (max-width: 600px) {
        .toolbar-controls,
        .profile-picker,
        .profile-picker select {
          width: 100%;
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoShellComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  onSelectProfile(value: string): void {
    const key: DemoProfileKey = value === 'b' ? 'b' : 'a';
    void this.state.selectProfile(key);
  }

  onReset(): void {
    void this.state.resetDemo();
  }
}

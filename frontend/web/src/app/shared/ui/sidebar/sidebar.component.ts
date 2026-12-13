import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';
import { LanguageService } from '../../../core/i18n/language.service';

@Component({
  selector: 'app-sidebar',
  standalone: true,
  imports: [RouterLink, RouterLinkActive],
  template: `
    <aside class="sidebar-container">
      <div class="sidebar-brand">
        <img src="assets/siname-mark.svg" width="38" height="38" alt="" />
        <span>SINAME <small>AI COACH</small></span>
      </div>
      <nav [attr.aria-label]="language.dictionary().nav.ariaLabel">
        <ul role="list">
          @for (item of navItems; track item.path) {
            <li>
              <a
                [routerLink]="item.path"
                routerLinkActive="active"
                ariaCurrentWhenActive="page"
                class="nav-link"
              >
                <svg viewBox="0 0 24 24" aria-hidden="true"><path [attr.d]="item.d" /></svg>
                <span class="nav-label">{{ language.dictionary().nav[item.key] }}</span>
              </a>
            </li>
          }
        </ul>
      </nav>
      <div class="rail-art" aria-hidden="true"></div>
      <div class="rail-foot">
        <span aria-hidden="true">///</span>
        {{ language.text('Análisis pospartida', 'Post-match analysis') }}
      </div>
    </aside>
  `,
  styles: [
    `
      :host {
        display: block;
        flex: none;
      }
      .sidebar-container {
        position: sticky;
        top: 0;
        width: var(--sidebar-width);
        height: 100dvh;
        overflow-y: auto;
        display: flex;
        flex-direction: column;
        background: var(--color-bg-sidebar);
        border-right: 1px solid var(--color-border);
        padding: 0 15px;
      }
      .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 24px 12px;
        color: #fff;
        text-decoration: none;
        font: 700 22px/1 var(--font-family-display);
        letter-spacing: 1.5px;
      }
      small {
        display: block;
        color: var(--nt-lime);
        font-size: 11px;
        letter-spacing: 3.3px;
        margin-top: 5px;
      }
      ul {
        list-style: none;
        padding: 26px 0 12px;
        border-top: 1px solid var(--color-border);
        display: grid;
        gap: 8px;
      }
      .nav-link {
        display: flex;
        align-items: center;
        gap: 12px;
        min-height: 50px;
        padding: 9px 10px 9px 13px;
        color: var(--color-text-secondary);
        font-size: 15px;
        line-height: 1.25;
        font-weight: 500;
        text-decoration: none;
        border-radius: 4px;
        transition: background 0.16s;
      }
      svg {
        width: 21px;
        height: 21px;
        fill: none;
        stroke: currentColor;
        stroke-width: 1.75;
        stroke-linejoin: round;
        stroke-linecap: round;
        flex: none;
      }
      .nav-link:hover {
        background: #24273d;
        color: white;
      }
      .active,
      .active:hover {
        color: var(--nt-lime);
        background: linear-gradient(100deg, #c6ff3d22, #c6ff3d08);
        box-shadow: inset 3px 0 currentColor;
        font-weight: 600;
      }
      .rail-foot {
        padding: 18px 4px;
        border-top: 1px solid var(--color-border);
        font-size: 13px;
        color: var(--color-text-secondary);
      }
      .rail-foot span {
        font: bold 14px var(--nt-mono);
        color: var(--nt-violet);
        margin-right: 6px;
      }
      .rail-art {
        margin-top: auto;
        height: 145px;
        background:
          linear-gradient(transparent, var(--color-bg-sidebar)),
          url('../../../../assets/siname-mark.svg') center/80% no-repeat;
        opacity: 0.07;
      }
      @media (max-width: 900px) {
        .sidebar-container {
          height: auto;
          position: static;
          width: auto;
          border-right: 0;
          border-bottom: 1px solid var(--color-border);
          padding: 0 12px 10px;
        }
        .sidebar-brand {
          font-size: 18px;
          padding: 14px 4px;
          width: fit-content;
        }
        .sidebar-brand img {
          width: 32px;
          height: 32px;
        }
        small {
          font-size: 10px;
          letter-spacing: 2px;
        }
        .rail-foot,
        .rail-art {
          display: none;
        }
        ul {
          grid-template-columns: repeat(6, 1fr);
          gap: 4px;
          padding: 8px 0 0;
        }
        .nav-link {
          flex-direction: column;
          justify-content: center;
          text-align: center;
          padding: 5px 2px;
          font-size: 13px;
          gap: 4px;
          min-height: 66px;
        }
        .active,
        .active:hover {
          box-shadow: inset 0 -2px currentColor;
        }
      }
      @media (max-width: 630px) {
        ul {
          grid-template-columns: repeat(3, 1fr);
        }
        .nav-link {
          min-height: 46px;
          flex-direction: row;
          gap: 5px;
          font-size: 12px;
        }
        .nav-link svg {
          width: 16px;
          height: 16px;
        }
      }
      @media (max-width: 370px) {
        .nav-link {
          flex-direction: column;
          min-height: 62px;
        }
      }
    `,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SidebarComponent {
  readonly language = inject(LanguageService);
  readonly navItems = [
    { path: '/resumen', key: 'summary', d: 'M3 3h7v7H3zM14 3h7v5h-7zM3 14h7v7H3zM14 12h7v9h-7z' },
    { path: '/partidas', key: 'matches', d: 'M3 10a9 9 0 1 1 1 7M3 4v6h6M12 7v5l4 2' },
    { path: '/informes', key: 'reports', d: 'M4 3h12l4 4v14H4zM8 16v-3m4 3V8m4 8v-5' },
    { path: '/coach', key: 'coach', d: 'M3 4h18v13H9l-6 4zM8 10h.2M12 10h.2M16 10h.2' },
    { path: '/marcador', key: 'vision', d: 'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6m4-3h10' },
    {
      path: '/cuenta',
      key: 'account',
      d: 'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21a8 7 0 0 1 16 0Z',
    },
  ] as const;
}

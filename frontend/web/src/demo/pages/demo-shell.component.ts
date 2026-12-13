import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';
import { DemoProfileKey } from '../synthetic-demo-api.service';

@Component({
  selector: 'app-demo-shell',
  standalone: true,
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  templateUrl: './demo-shell.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoShellComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  readonly steps = [{"path":"/demo","en":"Start","es":"Inicio"},{"path":"/demo/vinculo","en":"Linking","es":"Vínculo"},{"path":"/demo/perfil","en":"Profile","es":"Perfil"},{"path":"/demo/partidas","en":"Matches","es":"Partidas"},{"path":"/demo/informes","en":"Report","es":"Informe"},{"path":"/demo/progresion","en":"Progression","es":"Progresión"},{"path":"/demo/final","en":"Finish","es":"Final"}];

  onSelectProfile(value: string): void {
    const key: DemoProfileKey = value === 'b' ? 'b' : 'a';
    void this.state.selectProfile(key);
  }

  onReset(): void {
    void this.state.resetDemo();
  }
}

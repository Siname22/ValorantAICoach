import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';

@Component({
  selector: 'app-demo-link',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './demo-link.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoLinkComponent {
  readonly i18n = inject(DemoLangService);
}

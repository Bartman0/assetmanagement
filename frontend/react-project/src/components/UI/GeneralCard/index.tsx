import React from "react";
import "./GeneralCard.scss";
import { useReactToPrint } from "react-to-print";
import { UncontrolledTooltip } from "reactstrap";
import { EditIcon, PrintIcon } from "assets/images/xd";

interface Props {
  title: any;
  className?: string;
  children?: any;
  action?: any;
  print?: boolean;
  componentRef?: any;
}

export const GeneralCard = (props: Props) => {
  const componentRef = React.useRef<HTMLDivElement>(null);
  const print = useReactToPrint({ contentRef: componentRef, documentTitle: "Print" });

  return (
    <div className={`generalCard ${props.className || ""}`} ref={componentRef}>
      <div className="generalCard-header">
        <h6 className="generalCard-header-title">{props.title}</h6>
        {props.action && (
          <div className="action" role="button" onClick={props.action}>
            <img src={EditIcon} alt="" />
          </div>
        )}
        {props.print && (
          <div className="action" role="button" onClick={props.action}>
            <UncontrolledTooltip placement="right" target="printData">
              Print
            </UncontrolledTooltip>
            <div className="action" role="button" id="printData" onClick={() => print()}>
              <img src={PrintIcon} alt="" style={{ filter: "none" }} className="me-1" />
            </div>
          </div>
        )}
      </div>

      {props.children}
    </div>
  );
};
